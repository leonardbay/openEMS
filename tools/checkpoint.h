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

#ifndef CHECKPOINT_H
#define CHECKPOINT_H

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

#include "openems_global.h"

//! The state of a running simulation, as named buffers: what a checkpoint saves and a resumed run restores
/*!
  The engine, its extensions and the processings add what changes during the
  time loop (see fork/state-inventory.md). A buffer in host memory is added by
  its pointer, and is written from and read into its place directly; one
  elsewhere (on a device) by functions that copy it out and in. Names are
  unique: a prefix (SetPrefix()) keeps those of one owner apart.

  Exported: the GPU backend plugins add their device buffers (gpu_plugin.h).
  */
class OPENEMS_EXPORT StateList
{
public:
	struct Item
	{
		std::string name;
		size_t bytes;
		void* ptr;                                //!< the buffer in host memory, or NULL: through get and set
		std::function<void(void* dst)> get;       //!< copy the state into \a dst (bytes)
		std::function<void(const void* src)> set; //!< restore the state from \a src (bytes)
		//! or by ranges (a device's buffer, see AddRanges()): copy \a n bytes at \a offset out to \a dst, in from \a src
		std::function<void(void* dst, size_t offset, size_t n)> getRange;
		std::function<void(const void* src, size_t offset, size_t n)> setRange;
	};

	//! A buffer in host memory
	void Add(const std::string& name, void* ptr, size_t bytes);
	//! A single value in host memory
	template <typename T> void AddValue(const std::string& name, T& value) {Add(name, &value, sizeof(T));}
	//! A buffer copied out and in by functions
	void Add(const std::string& name, size_t bytes, std::function<void(void*)> get, std::function<void(const void*)> set);
	//! A buffer copied out and in by ranges, e.g. on a device: a save or a load holds a range of it at a time, not all of it
	void AddRanges(const std::string& name, size_t bytes, std::function<void(void* dst, size_t offset, size_t n)> get,
	               std::function<void(const void* src, size_t offset, size_t n)> set);

	//! Put \a prefix in front of the names added from now on (and return the one before)
	std::string SetPrefix(const std::string& prefix) {std::string was=m_Prefix; m_Prefix=prefix; return was;}
	const std::string& GetPrefix() const {return m_Prefix;}

	const std::vector<Item>& Items() const {return m_Items;}
	size_t TotalBytes() const;

protected:
	std::vector<Item> m_Items;
	std::string m_Prefix;
};

namespace Checkpoint
{
	//! Save \a header and the state of \a list in \a file: false with the reason in \a why
	/*!
	  Written to "<file>.tmp", synced to the disk and renamed to \a file once
	  complete, so a failed or interrupted save leaves the last state file as it
	  was.
	  */
	bool Save(const std::string& file, const std::string& header, const StateList& list, std::string& why);
	//! Restore the state of \a list from \a file
	/*!
	  Refused (false, the reason in \a why, nothing restored) unless the file's
	  header equals \a header and its sections are exactly those of \a list,
	  by name, order and size, each with its checksum: all of it is checked
	  first, streaming through the file, then each part is read into its place.
	  */
	bool Load(const std::string& file, const std::string& header, const StateList& list, std::string& why);
	//! Whether \a file is a whole state file of a run with this \a header: the header, and every part read through
	//! with its checksum (not yet compared with a run's parts, see Load()); false with the reason in \a why
	bool CheckFile(const std::string& file, const std::string& header, std::string& why);
}

#endif // CHECKPOINT_H
