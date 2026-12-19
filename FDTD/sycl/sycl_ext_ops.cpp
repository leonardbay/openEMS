/*
*	Copyright (C) 2026 Thorsten Liebig (Thorsten.Liebig@gmx.de)
*	Copyright (C) 2026 Alexandru Iercosan-Lucaci (alex.lucaci@alacrity.ro)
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

#include "sycl_internal.h"
#include "FDTD/kernels/ext_ops.h"
#include "tools/checkpoint.h"
#include <functional>

template <typename Op>
static void Run(GPU_Backend_SYCL::Impl* d, const char* name, const void* op, uint64_t begin, uint64_t end, bool serial, const CM_PointFilter& filter)
{
	const Op o = *(const Op*)op;
	const CM_PointFilter f = filter;
	if (serial)
	{
		// points that share an edge, in their order
		SYCL_Check(name, [&] {
			d->Queue().single_task([=]() {
				for (uint64_t n=begin; n<end; ++n)
					if (f(n))
						o(n);
			});
		});
	}
	else
		SYCL_Launch(d, name, end-begin, 1, 1, [=](size_t i, size_t, size_t) {
			const uint64_t n = begin + i;
			if (f(n))
				o(n);
		});
}

void* GPU_Backend_SYCL::DeviceAlloc(size_t bytes, const void* host)
{
	return d->Alloc<char>(bytes, (const char*)host);
}

void GPU_Backend_SYCL::DeviceDownload(void* host, const void* dev, size_t bytes)
{
	SYCL_Check("download", [&] {d->Queue().memcpy(host, dev, bytes);});
	d->Flush();
}

void GPU_Backend_SYCL::DeviceUpload(void* dev, const void* host, size_t bytes)
{
	SYCL_Check("upload", [&] {d->Queue().memcpy(dev, host, bytes);});
	d->Flush();
}

void GPU_Backend_SYCL::GetState(StateList& state)
{
	// as the HIP backend's (hip_ext_ops.hip): each buffer as it is in use when the state is saved
	// or restored, since the fused step swaps the fields and the voltages' state with its second
	// buffers (sycl_cell_model.cpp)
	Impl* const impl = d;
	GPU_Backend_SYCL* const self = this;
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
			add("field_dft." + std::to_string(i), impl->field_dfts[i].region.total*impl->field_dfts[i].count*sizeof(SYCL_Float2),
			    [impl, i]() {return (void*)impl->field_dfts[i].sums;});
}

float* GPU_Backend_SYCL::DeviceField(bool currents)
{
	return currents ? d->curr : d->volt;
}

void GPU_Backend_SYCL::RunPoints(GPU_PointOp kind, const void* op, uint64_t begin, uint64_t end, bool serial, const CM_PointFilter& filter)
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
