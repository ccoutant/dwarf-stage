#!/usr/bin/python3

"""
Copyright © 2023 Cary Coutant

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the
Free Software Foundation, either version 3 of the License, or (at your
option) any later version.

This program is distributed in the hope that it will be useful, but
WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General
Public License for more details.

You should have received a copy of the GNU General Public License along
with this program. If not, see <https://www.gnu.org/licenses/>.
"""

import os
import sys
import re
import getopt
import glob
import json

def usage():
    sys.stderr.write("usage: gen-search-json.py [-x stopwords] [-v dwarf-version] source-directory json-file\n")

issue_column_fields = [
    "propid", "title", "author", "champion", "type", "status", "updated"
]

root_dir = ""
version = ""
stopwords_file = "stopwords.txt"

try:
    opts, args = getopt.getopt(sys.argv[1:], "hcor:v:t:")
except getopt.GetoptError as err:
    sys.stderr.write(str(err) + "\n")
    usage()
    sys.exit(2)
for o, a in opts:
    if o == "-h":
        usage()
        sys.exit(0)
    elif o == "-x":
        stopwords_file = a
    elif o == "-v":
        version = a

if len(args) < 2:
    usage()
    sys.exit(2)

source_dir = args[0]
dest_file = args[1]

dest_dir = os.path.dirname(dest_file)

for f in [source_dir, dest_dir]:
    if f and not os.path.exists(f):
        sys.stderr.write("error: %s does not exist\n" % f)
        sys.exit(1)

# Read the stopwords file.
# All words before the "#" separator are stopwords.
# Words after the separator contain a file count and a word count.
# The user should manually move any words that should be stopwords
# above the separator.

stopwords = set()
if os.path.exists(stopwords_file):
    with open(stopwords_file, 'r', encoding="utf-8") as f:
        while True:
            l = f.readline().strip()
            if not l or l.startswith("#"):
                break
            stopwords.add(l.split("\t")[0])

word_list = { }
full_text_index = { }
suffix_stripping = { }

# Read the metadata from an issue file.

def read_metadata(f):
    metadata = { }
    while True:
        l = f.readline().strip()
        if not l:
            break
        m = re.match(r"([^:]+):\s*(.*)", l)
        if m:
            metadata[m.group(1).lower()] = m.group(2)
    return metadata

# For DW_TAG_, DW_AT_, etc., index the full word and the two parts.

def subwords(word):
    ret = [word]
    m = re.match(r"(DW_[A-Z]+)_(.*)", word)
    if m:
        ret.append(m.group(1))
        ret.append(m.group(2))
    return ret

# Strip suffixes from word.

def strip_suffixes(word):
    return word

# Scan text of an issue file and add its words to word_list
# and to full_text_index.

def add_words_to_index(propid, text):
    for ww in re.findall(r"\w[\w']*\w", text):
        ww = ww.strip('_')
        if len(ww) < 2 or re.match(r"\d+", ww):
            continue
        for w in subwords(ww):
            w = strip_suffixes(w.lower())
            if len(ww) < 2 or w in stopwords:
                continue
            n = word_list.get(w, 0)
            word_list[w] = n + 1
            if not w in full_text_index:
                full_text_index[w] = set()
            full_text_index[w].add(propid)

# Find all issue files.

issue_files = sorted(glob.glob(source_dir + "/*.md"))

# Read each issue and scan for words to add to the index.

for source_file in issue_files:
    with open(source_file, 'r', encoding="utf-8") as f:
        metadata = read_metadata(f)
        if version and version != metadata.get("version", ""):
            continue
        add_words_to_index(metadata.get("propid", ""), f.read())

# Generate JSON code for the table of issues.

# json_out = ""
# with open(dest_file, 'w', encoding="utf-8") as f:
#    f.write(json_out)


# Rewrite the stopwords file.
# Add other found words below the separator with file and word counts.
# These can be moved manually above the separator.

stopwords2 = [ ]
for e in word_list.items():
    w = e[0]
    nfiles = len(full_text_index[w])
    stopwords2.append((w, nfiles, e[1]))
stopwords2.sort(key=lambda e: e[1], reverse=True)

with open(stopwords_file, 'w', encoding="utf-8") as f:
    for w in sorted(stopwords):
        f.write(w + '\n')
    f.write('### Words above this line are stop words.\n')
    for e in stopwords2:
        f.write(e[0] + '\t' + str(e[1]) + '\t' + str(e[2]) + '\n')
