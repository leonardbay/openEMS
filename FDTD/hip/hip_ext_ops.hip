/*
*	Copyright (C) 2026 Thorsten Liebig (Thorsten.Liebig@gmx.de)
*
*	This program is free software: you can redistribute it and/or modify
*	it under the terms of the GNU General Public License as published by
*	the Free Software Foundation, either version 3 of the License, or
*	(at your option) any later version.
*
*	This program is distributed in the hope that it will be useful,
*	but WITHOUT ANY WARRANTY; without even the implied warranty of
*	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
*	GNU General Public License for more details.
*
*	You should have received a copy of the GNU General Public License
*	along with this program.  If not, see <http://www.gnu.org/licenses/>.
*/

// The memory and the launches of the device extensions of every backend on the cell model
// (FDTD/gpu_ext.h): one kernel template runs any point operation of FDTD/kernels/ext_ops.h.

#include "hip/hip_runtime.h"

#include "hip_internal.h"
#include "FDTD/kernels/ext_ops.h"
#include "tools/checkpoint.h"
#include <functional>

template <typename Op>
__global__ void run_points(Op op, uint64_t begin, uint64_t end, CM_PointFilter f)
{
	const uint64_t n = begin + (uint64_t)blockIdx.x*blockDim.x + threadIdx.x;
	if ((n<end) && f(n))
		op(n);
}

// points that share an edge, in their order
template <typename Op>
__global__ void run_points_serial(Op op, uint64_t begin, uint64_t end, CM_PointFilter f)
{
	if (blockIdx.x*blockDim.x + threadIdx.x != 0)
		return;
	for (uint64_t n=begin; n<end; ++n)
		if (f(n))
			op(n);
}

template <typename Op>
static void Run(GPU_Backend_HIP::Impl* d, const char* name, const void* op, uint64_t begin, uint64_t end, bool serial, const CM_PointFilter& f)
{
	const Op& o = *(const Op*)op;
	if (serial)
		HIP_Launch(d, name, run_points_serial<Op>, 1, 1, 1, o, begin, end, f);
	else
		HIP_Launch(d, name, run_points<Op>, end-begin, 1, 1, o, begin, end, f);
}

void* GPU_Backend_HIP::DeviceAlloc(size_t bytes, const void* host)
{
	return d->Alloc<char>(bytes, (const char*)host);
}

void GPU_Backend_HIP::DeviceDownload(void* host, const void* dev, size_t bytes)
{
	HIP_Check(hipMemcpyAsync(host, dev, bytes, hipMemcpyDeviceToHost, d->Stream()), "download");
	d->Flush();
}

void GPU_Backend_HIP::DeviceUpload(void* dev, const void* host, size_t bytes)
{
	HIP_Check(hipMemcpyAsync(dev, host, bytes, hipMemcpyHostToDevice, d->Stream()), "upload");
	d->Flush();
}

void GPU_Backend_HIP::GetState(StateList& state)
{
	// each buffer as it is in use when the state is saved or restored: the fused step swaps
	// the fields and the voltages' state with its second buffers
	Impl* const impl = d;
	GPU_Backend_HIP* const self = this;
	auto add = [&](const std::string& name, size_t bytes, std::function<void*()> ptr)
	{
		state.AddRanges(name, bytes, [self, ptr](void* host, size_t off, size_t n) {self->DeviceDownload(host, (char*)ptr() + off, n);},
		                             [self, ptr](const void* host, size_t off, size_t n) {self->DeviceUpload((char*)ptr() + off, host, n);});
	};
	const size_t field = 3*impl->numCells*sizeof(float);
	add("volt", field, [impl]() {return (void*)impl->volt;});
	add("curr", field, [impl]() {return (void*)impl->curr;});
	for (int f=0; f<2; ++f)
		if (impl->cm_state_size[f])
			add("cell_state." + std::to_string(f), impl->cm_state_size[f]*sizeof(float), [impl, f]() {return (void*)impl->cm_field[f].state;});
	for (size_t i=0; i<impl->field_dfts.size(); ++i)
		if (impl->field_dfts[i].sums)
			add("field_dft." + std::to_string(i), (size_t)impl->field_dfts[i].region.total*impl->field_dfts[i].count*sizeof(float2),
			    [impl, i]() {return (void*)impl->field_dfts[i].sums;});
}

float* GPU_Backend_HIP::DeviceField(bool currents)
{
	return currents ? d->curr : d->volt;
}

void GPU_Backend_HIP::RunPoints(GPU_PointOp kind, const void* op, uint64_t begin, uint64_t end, bool serial, const CM_PointFilter& filter)
{
	if (end<=begin)
		return;
	switch (kind)
	{
#define RUN(K, T, name) case K: Run<T>(d, #name, op, begin, end, serial, filter); break;
	CM_POINT_OPS(RUN)
#undef RUN
	}
}
