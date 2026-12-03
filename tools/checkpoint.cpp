/*
*	Copyright (C) 2026 Leonard Bay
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

#include "checkpoint.h"

#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <exception>
#include <filesystem>
#include <sstream>
#include <system_error>
#include <zlib.h>

#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#endif

// The file: the magic, the version, the header (length and text), the number of
// sections, then per section its name (length and text), its size, its bytes and
// the CRC-32 of its bytes. Native byte order: a state is resumed by the same build.
static const char MAGIC[8] = {'O','E','M','S','C','K','P','T'};
static const uint32_t VERSION = 1;
//! The most a load holds at once besides the parts copied through functions (device buffers)
static const size_t CHUNK = 8u<<20;

void StateList::Add(const std::string& name, void* ptr, size_t bytes)
{
	char* p = static_cast<char*>(ptr);
	m_Items.push_back({m_Prefix + name, bytes, ptr,
		[p, bytes](void* dst) {memcpy(dst, p, bytes);}, [p, bytes](const void* src) {memcpy(p, src, bytes);}, nullptr, nullptr});
}

void StateList::Add(const std::string& name, size_t bytes, std::function<void(void*)> get, std::function<void(const void*)> set)
{
	m_Items.push_back({m_Prefix + name, bytes, NULL, get, set, nullptr, nullptr});
}

void StateList::AddRanges(const std::string& name, size_t bytes, std::function<void(void*, size_t, size_t)> get,
                          std::function<void(const void*, size_t, size_t)> set)
{
	m_Items.push_back({m_Prefix + name, bytes, NULL, nullptr, nullptr, get, set});
}

size_t StateList::TotalBytes() const
{
	size_t sum = 0;
	for (const Item& it : m_Items)
		sum += it.bytes;
	return sum;
}

static uLong CrcUpdate(uLong crc, const char* data, size_t bytes)
{
	while (bytes)   // crc32() takes a uInt length
	{
		const uInt n = (uInt)std::min<size_t>(bytes, 1u<<30);
		crc = crc32(crc, reinterpret_cast<const Bytef*>(data), n);
		data += n;
		bytes -= n;
	}
	return crc;
}

static uint32_t Crc(const char* data, size_t bytes)
{
	return (uint32_t)CrcUpdate(crc32(0L, Z_NULL, 0), data, bytes);
}

//! The file's data on the disk; a file system that cannot sync (EINVAL, ENOTSUP) is taken as it is
static bool SyncFile(FILE* f)
{
#ifdef _WIN32
	return _commit(_fileno(f))==0;
#else
	return (fsync(fileno(f))==0) || (errno==EINVAL) || (errno==ENOTSUP);
#endif
}

namespace
{
	struct File
	{
		FILE* f = nullptr;
		~File() {if (f) fclose(f);}
		bool Write(const void* p, size_t n) {return fwrite(p, 1, n, f) == n;}
		bool Read(void* p, size_t n) {return fread(p, 1, n, f) == n;}
		template <typename T> bool Put(T v) {return Write(&v, sizeof(T));}
		template <typename T> bool Get(T& v) {return Read(&v, sizeof(T));}
		bool PutText(const std::string& s) {return Put<uint32_t>((uint32_t)s.size()) && Write(s.data(), s.size());}
		bool GetText(std::string& s, uint32_t limit)
		{
			uint32_t n;
			if (!Get(n) || n>limit) return false;
			s.resize(n);
			return Read(&s[0], n);
		}
		//! Close it: false if the data couldn't be written (some file systems tell only now)
		bool Close() {const bool ok = (fclose(f)==0); f = nullptr; return ok;}
	};
}

bool Checkpoint::Save(const std::string& file, const std::string& header, const StateList& list, std::string& why)
{
	const std::string tmp = file + ".tmp";
	File out;
	out.f = fopen(tmp.c_str(), "wb");
	if (!out.f)
	{
		why = "can't open " + tmp + " to write";
		return false;
	}
	bool ok;
	try
	{
		ok = out.Write(MAGIC, sizeof(MAGIC)) && out.Put(VERSION) && out.PutText(header)
			&& out.Put<uint32_t>((uint32_t)list.Items().size());
		std::vector<char> buf;
		for (const StateList::Item& it : list.Items())
		{
			if (!ok) break;
			ok = out.PutText(it.name) && out.Put<uint64_t>(it.bytes);
			if (it.getRange)
			{
				// a range at a time: the save holds CHUNK bytes of it, not all of it
				uLong sum = crc32(0L, Z_NULL, 0);
				buf.resize(std::min<size_t>(it.bytes, CHUNK));
				for (size_t off=0; ok && (off<it.bytes); )
				{
					const size_t k = std::min<size_t>(it.bytes-off, CHUNK);
					it.getRange(buf.data(), off, k);
					ok = out.Write(buf.data(), k);
					sum = CrcUpdate(sum, buf.data(), k);
					off += k;
				}
				ok = ok && out.Put<uint32_t>((uint32_t)sum);
				continue;
			}
			const char* data = static_cast<const char*>(it.ptr);
			if (!data && it.bytes)
			{
				buf.resize(it.bytes);
				it.get(buf.data());
				data = buf.data();
			}
			ok = ok && out.Write(data, it.bytes) && out.Put<uint32_t>(Crc(data, it.bytes));
		}
		ok = ok && (fflush(out.f)==0) && SyncFile(out.f);
	}
	catch (const std::exception& e)
	{
		out.Close();
		remove(tmp.c_str());
		why = std::string("saving the state failed: ") + e.what();
		return false;
	}
	ok = out.Close() && ok;
	if (!ok)
	{
		why = "writing " + tmp + " failed (disk full?)";
		remove(tmp.c_str());
		return false;
	}
	// replaces the last state file, on Windows too
	std::error_code ec;
	std::filesystem::rename(tmp, file, ec);
	if (ec)
	{
		why = "can't rename " + tmp + " to " + file + ": " + ec.message();
		remove(tmp.c_str());
		return false;
	}
	return true;
}

//! The file's magic, version, header and number of sections; false with the reason in \a why
static bool ReadHead(File& in, const std::string& file, const std::string& header, size_t count_wanted, std::string& why)
{
	char magic[sizeof(MAGIC)];
	uint32_t version;
	if (!in.Read(magic, sizeof(magic)) || memcmp(magic, MAGIC, sizeof(MAGIC)) || !in.Get(version))
	{
		why = file + " is not an openEMS state file";
		return false;
	}
	if (version != VERSION)
	{
		std::ostringstream s;
		s << file << " is a state file of version " << version << ", this openEMS reads version " << VERSION;
		why = s.str();
		return false;
	}
	std::string theirs;
	if (!in.GetText(theirs, 1u<<30))
	{
		why = file + " is cut short (its header)";
		return false;
	}
	if (theirs != header)
	{
		// the first line that differs says why
		std::istringstream a(theirs), b(header);
		std::string la, lb;
		while (std::getline(a, la) && std::getline(b, lb) && la==lb) {}
		auto cut = [](std::string s) {s.erase(0, s.find_first_not_of(" \t")); return s.size()>200 ? s.substr(0, 200) + "..." : s;};
		why = "the state in " + file + " is of another simulation or build: it has \"" + cut(la) + "\", this run \"" + cut(lb) + "\"";
		return false;
	}
	uint32_t count;
	if (!in.Get(count))
	{
		why = file + " is cut short";
		return false;
	}
	if ((count_wanted != (size_t)-1) && (count != count_wanted))
	{
		std::ostringstream s;
		s << file << " holds " << count << " parts of a state, this run has " << count_wanted;
		why = s.str();
		return false;
	}
	return true;
}

bool Checkpoint::CheckFile(const std::string& file, const std::string& header, std::string& why)
{
	File in;
	in.f = fopen(file.c_str(), "rb");
	if (!in.f)
	{
		why = "can't open " + file;
		return false;
	}
	if (!ReadHead(in, file, header, (size_t)-1, why))
		return false;
	// the number of parts: read again, ReadHead() checked only that it is there
	if (fseek(in.f, 0, SEEK_SET) != 0)
	{
		why = "can't read " + file;
		return false;
	}
	char magic[sizeof(MAGIC)];
	uint32_t version, count;
	std::string head;
	if (!in.Read(magic, sizeof(magic)) || !in.Get(version) || !in.GetText(head, 1u<<30) || !in.Get(count))
	{
		why = file + " is cut short";
		return false;
	}
	std::vector<char> buf(CHUNK);
	for (uint32_t n=0; n<count; ++n)
	{
		std::string name;
		uint64_t bytes;
		uint32_t crc;
		if (!in.GetText(name, 1u<<16) || !in.Get(bytes))
		{
			why = file + " is cut short";
			return false;
		}
		uLong sum = crc32(0L, Z_NULL, 0);
		for (uint64_t left=bytes; left; )
		{
			const size_t k = (size_t)std::min<uint64_t>(left, CHUNK);
			if (!in.Read(buf.data(), k))
			{
				why = file + " is cut short (in " + name + ")";
				return false;
			}
			sum = CrcUpdate(sum, buf.data(), k);
			left -= k;
		}
		if (!in.Get(crc))
		{
			why = file + " is cut short (in " + name + ")";
			return false;
		}
		if (crc != (uint32_t)sum)
		{
			why = file + " is damaged: " + name + " fails its checksum";
			return false;
		}
	}
	char extra;
	if (in.Read(&extra, 1))
	{
		why = file + " has more after its last part";
		return false;
	}
	return true;
}

bool Checkpoint::Load(const std::string& file, const std::string& header, const StateList& list, std::string& why)
{
	const std::vector<StateList::Item>& items = list.Items();
	// pass 0: the header, every part's name and size and checksum, streamed, nothing restored;
	// pass 1: each part into its place (a part copied through a function in one buffer of its size)
	for (int pass=0; pass<2; ++pass)
	{
		File in;
		in.f = fopen(file.c_str(), "rb");
		if (!in.f)
		{
			why = "can't open " + file;
			return false;
		}
		if (!ReadHead(in, file, header, items.size(), why))
			return false;
		std::vector<char> buf;
		for (size_t n=0; n<items.size(); ++n)
		{
			const StateList::Item& it = items[n];
			std::string name;
			uint64_t bytes;
			uint32_t crc;
			if (!in.GetText(name, 1u<<16) || !in.Get(bytes))
			{
				why = file + " is cut short";
				return false;
			}
			if (name != it.name || bytes != it.bytes)
			{
				std::ostringstream s;
				s << "the state in " << file << " doesn't fit this run: its part " << n << " is " << name << " (" << bytes
				  << " bytes), this run's " << it.name << " (" << it.bytes << " bytes)";
				const auto fd = [](const std::string& x) {return (x.find("field_dft")!=std::string::npos) || (x.find("FD_Field")!=std::string::npos);};
				if (fd(name) || fd(it.name))
					s << ": the frequency domain sums were kept on the GPU in one run and on the host in the other (the GPU had too "
					     "little free memory for them in one, or OPENEMS_GPU_DUMPS differs)";
				why = s.str();
				return false;
			}
			bool ok = true;
			if (pass==0)
			{
				uLong sum = crc32(0L, Z_NULL, 0);
				buf.resize(std::min<size_t>(bytes, CHUNK));
				for (uint64_t left=bytes; ok && left; )
				{
					const size_t k = (size_t)std::min<uint64_t>(left, CHUNK);
					ok = in.Read(buf.data(), k);
					sum = CrcUpdate(sum, buf.data(), k);
					left -= k;
				}
				ok = ok && in.Get(crc);
				if (ok && (crc != (uint32_t)sum))
				{
					why = file + " is damaged: " + name + " fails its checksum";
					return false;
				}
			}
			else if (it.ptr)
				ok = in.Read(it.ptr, bytes) && in.Get(crc);
			else if (it.setRange)
			{
				buf.resize(std::min<size_t>(bytes, CHUNK));
				for (uint64_t off=0; ok && (off<bytes); )
				{
					const size_t k = (size_t)std::min<uint64_t>(bytes-off, CHUNK);
					ok = in.Read(buf.data(), k);
					if (ok)
						it.setRange(buf.data(), (size_t)off, k);
					off += k;
				}
				ok = ok && in.Get(crc);
			}
			else if (bytes)
			{
				buf.resize(bytes);
				ok = in.Read(buf.data(), bytes) && in.Get(crc);
				if (ok)
					it.set(buf.data());
			}
			else
				ok = in.Get(crc);
			if (!ok)
			{
				why = file + " is cut short (in " + name + ")";
				return false;
			}
		}
		char extra;
		if ((pass==0) && in.Read(&extra, 1))
		{
			why = file + " has more after its last part";
			return false;
		}
	}
	return true;
}
