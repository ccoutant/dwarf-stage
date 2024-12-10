#!/usr/bin/python3

"""
md-wrapper

Convert markdown source to HTML using templates.

-r root-dir
   Specifies the root directory of the destination doc tree.
   The {{root}} variable in templates is substituted with the
   relative path to the root directory from the destination doc.

-t template-file
   Specifies the template file to use.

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
import subprocess
import re
import getopt
import markdown
import html

def usage():
    sys.stderr.write("usage: md-wrapper.py [-r root-dir] [-t template-file] source.md dest.html\n")

root_dir = ""
template_file = ""

try:
    opts, args = getopt.getopt(sys.argv[1:], "hr:t:")
except getopt.GetoptError as err:
    sys.stderr.write(str(err) + "\n")
    usage()
    sys.exit(2)
for o, a in opts:
    if o == "-h":
        usage()
        sys.exit(0)
    if o == "-r":
        root_dir = a
    elif o == "-t":
        template_file = a

if len(args) < 2:
    usage()
    sys.exit(2)

source_file = args[0]
dest_html_file = args[1]

dest_dir = os.path.dirname(dest_html_file)
template_dir = os.path.dirname(template_file)

for f in [source_file, dest_dir, template_file]:
    if not os.path.exists(f):
        sys.stderr.write("error: %s does not exist\n" % f)
        sys.exit(1)

root_path = os.path.relpath(root_dir, dest_dir)
(basename, ext) = os.path.splitext(os.path.basename(dest_html_file))
self_class = "self:" + basename

# Read the template file.
with open(template_file, 'r', encoding="utf-8") as f:
    template = f.read()

# Process includes in template.
def repl_includes(m):
    v = m.group(1)
    include_file = os.path.join(template_dir, v)
    with open(include_file, 'r', encoding="utf-8") as f:
        include_text = f.read()
    return include_text
template = re.sub(r"{{\s*@(\S+)\s*}}", repl_includes, template)

# Reads metadata from file.
def read_metadata(f):
    metadata = {}
    while True:
        l = f.readline().strip()
        if not l:
            break
        m = re.match(r"([^:]+):\s*(.*)", l)
        if m:
            metadata[m.group(1).lower()] = m.group(2)
    return metadata

# Read the source file, parsing the metadata into the metadata dictionary,
# and the rest into text.
with open(source_file, 'r', encoding="utf-8") as f:
    metadata = read_metadata(f)
    source_text = f.read()

# For issue pages, find any referenced revisions, and build a table row
# with links to the ancillary pages.
revisions_list = []
revisions_row = ""
if "propid" in metadata:
    revisions_str = metadata.get("revisions")
    if revisions_str:
        revisions_list = sorted([v.strip() for v in revisions_str.split(",")])
        revisions_refs = ""
        for i in range(len(revisions_list)):
            rev_link = f"{basename}-{i+1}{ext}"
            revisions_refs += f'[rev{i+1}]: {rev_link}\n'
        revisions_refs += f'[rev0]: {basename}{ext}\n'
        source_text += "\n" + revisions_refs

# Add additional template variables to metadata.
metadata['root'] = root_path
metadata[self_class] = "self"
metadata["revisions"] = revisions_row

# Generates the HTML output given template, source_text, and metadata.
# For markdown-formatted files, also generates a side file with original
# markdown source.
def generate_html(template, source_text, metadata, dest_html_file):
    if "format" in metadata and metadata["format"] != "markdown":
        metadata["content"] = '<pre class=\"proposal\">\n' + html.escape(source_text) + "</pre>\n"
    else:
        metadata["content"] = markdown.markdown(source_text, extensions = ['tables'])
        if "propid" in metadata and dest_html_file.endswith(".html"):
            # Generate a .txt file with the original markdown source
            # alongside the .html file.
            dest_md_file = dest_html_file.replace(".html", ".txt")
            with open(dest_md_file, 'w', encoding="utf-8") as f:
                if "title" in metadata:
                    f.write("# " + metadata["title"] + "\n\n")
                f.write(source_text)
            md_link = os.path.relpath(dest_md_file, dest_dir)
            metadata["mdsource"] = f'<div class="mdsource"><a href="{md_link}" >View Markdown Source</a></div>'

    # Substitution function for replacing template variables.
    # Treats "{{varname}}" as a substitution from the metadata dictionary.
    def repl_meta(m):
        v = m.group(1)
        if v in metadata:
            return metadata[v]
        return ""
    html_out = re.sub(r"{{\s*(\S+)\s*}}", repl_meta, template)

    # Write the HTML output.
    with open(dest_html_file, 'w', encoding="utf-8") as f:
        f.write(html_out)
    return

# Generate HTML for the original file.
generate_html(template, source_text, metadata, dest_html_file)

# Look for old revisions of interest and process those.
for i in range(len(revisions_list)):
    rev_date = revisions_list[i]
    # Find the git hash for this revision.
    proc = subprocess.run(["git", "rev-list", "--before", f"{rev_date} 23:59:59 -0700", "-1", "main"],
                          encoding="UTF-8",
                          stdout=subprocess.PIPE)
    if proc.returncode:
        sys.stderr.write(f"Error {proc.returncode} from git rev-list\n")
        continue
    git_hash = proc.stdout.strip()

    # Get the contents of the file at that revision.
    with subprocess.Popen(["git", "show", f"{git_hash}:{source_file}",],
                        encoding="UTF-8",
                        stdout=subprocess.PIPE) as proc:
        metadata = read_metadata(proc.stdout)
        source_text = proc.stdout.read()

    preamble = """
_This is a previous version of the proposal.
[Return to the current version][rev0]._

"""
    source_text = preamble + source_text + "\n" + revisions_refs

    # Add additional template variables to metadata.
    metadata['root'] = root_path
    metadata[self_class] = "self"
    metadata["revisions"] = revisions_row

    # Generate HTML for the old revision page.
    dest_rev_file = os.path.join(dest_dir, f"{basename}-{i+1}{ext}")
    generate_html(template, source_text, metadata, dest_rev_file)
