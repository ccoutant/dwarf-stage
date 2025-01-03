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
import difflib

def usage():
    sys.stderr.write("usage: md-wrapper.py [-r root-dir] [-t template-file] source.md dest.html\n")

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

# Generates the HTML output given template, source_text, and metadata.
def generate_html(template, source_text, metadata, dest_html_file):
    metadata["content"] = source_text

    # Substitution function for replacing template variables.
    # Treats "{{varname}}" as a substitution from the metadata dictionary.
    def repl_vars(m):
        v = m.group(1)
        if v in metadata:
            return metadata[v]
        return ""
    html_out = re.sub(r"{{\s*(\S+)\s*}}", repl_vars, template)

    # Write the HTML output.
    with open(dest_html_file, 'w', encoding="utf-8") as f:
        f.write(html_out)
    return

# Compares two text files.
def compare_source_texts(old, new):
    differ = difflib.Differ()
    diff_out = list(differ.compare(old.splitlines(keepends = True), new.splitlines(keepends = True)))
    diff_out.append('$')

    # Each line of Differ output is preceded by '+', '-', ' ', or '?'.
    # Ignore the '?' lines, which are used to identify diffs within a line.
    # Collect chunks of lines that begin with the same character,
    # then wrap those chunks in a <pre> block with the appropriate
    # class.
    html_out = ''
    chunk = ''
    which = ''
    which_classes = { '+': 'new', '-': 'old', ' ': 'both'}
    for l in diff_out:
        if l[0] == "?":
            continue
        if not which:
            which = l[0]
        if l[0] != which:
            which_class = which_classes.get(which, '')
            html_out += f'<pre class="proposal {which_class}">\n'
            html_out += html.escape(chunk)
            html_out += '</pre>\n'
            chunk = ''
            which = l[0]
        chunk += l[2:]
    return html_out


root_dir = ""
template_file = ""

markdown_extensions = ['tables']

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

# Read the source file, parsing the metadata into the metadata dictionary,
# and the rest into text.
with open(source_file, 'r', encoding="utf-8") as f:
    metadata = read_metadata(f)
    source_text = f.read()

latest_rev_date = metadata.get('revised-date', '')

if "markdown-extensions" in metadata:
    for ext in metadata["markdown-extensions"].split(","):
        markdown_extensions.append(ext.strip())

# For issue pages, find any referenced revisions, and build a table row
# with links to the ancillary pages.
revisions_list = []
revisions_refs = ''
if "propid" in metadata:
    revisions_str = metadata.get("revisions")
    if revisions_str:
        revisions_list = sorted([v.strip() for v in revisions_str.split(",")])
        revisions_refs = f'[orig]: {basename}-orig{ext}\n'
        for i in range(len(revisions_list) - 1):
            revisions_refs += f'[rev{i+1}]: {basename}-r{i+1}{ext}\n'
        revisions_refs += f'[latest]: {basename}{ext}\n'
        for i in range(len(revisions_list)):
            revisions_refs += f'[diff{i+1}]: {basename}-diff{i+1}{ext}\n'

# Add additional template variables to metadata.
metadata['root'] = root_path
metadata['pageid'] = "page-" + basename
metadata[self_class] = "self"

# For markdown proposals, generate a .txt file with the original
# markdown source alongside the .html file.
source_format = metadata.get("format", "markdown")
if ("propid" in metadata and
      source_format == "markdown" and
      dest_html_file.endswith(".html")):
    dest_md_file = dest_html_file.replace(".html", ".txt")
    with open(dest_md_file, 'w', encoding="utf-8") as f:
        if "title" in metadata:
            f.write("# " + metadata["title"] + "\n\n")
        f.write(source_text)
    md_link = os.path.relpath(dest_md_file, dest_dir)
    metadata["mdsource"] = f'<div class="mdsource"><a href="{md_link}" >View Markdown Source</a></div>'

# Generate HTML for the page.
if source_format == "markdown":
    annotated_text = source_text + "\n" + revisions_refs
    formatted_text = markdown.markdown(annotated_text, extensions = markdown_extensions)
else:
    formatted_text = '<pre class="proposal">\n' + html.escape(source_text) + '</pre>\n'

generate_html(template, formatted_text, metadata, dest_html_file)

metadata["mdsource"] = ''

# Look for old revisions of interest and process those.
if revisions_list:
    nrevisions = len(revisions_list)
    revisions_list.append('')
    git_hashes = []
    for i in range(nrevisions):
        rev_date = revisions_list[i]
        # Find the git hash for this revision.
        cmd = ["git", "rev-list", "--before", f"{rev_date} 23:59:59 -0800", "-1", "main"]
        proc = subprocess.run(cmd, encoding="UTF-8", stdout=subprocess.PIPE)
        if proc.returncode:
            sys.stderr.write(f"Error {proc.returncode} from git rev-list\n")
            sys.exit(1)
        git_hashes.append(proc.stdout.strip())

    # Get the contents of the original version.
    latest_source_text = source_text
    git_hash = git_hashes[0]
    cmd = ["git", "show", f"{git_hash}:{source_file}"]
    with subprocess.Popen(cmd, encoding="UTF-8", stdout=subprocess.PIPE) as proc:
        orig_metadata = read_metadata(proc.stdout)
        source_text = proc.stdout.read()

    # Replace revised-date in metadata.
    metadata['revised-date'] = orig_metadata.get('revised-date', '')
    rev_date = "original"

    # Generate HTML for the original proposal.
    preamble = "_This is the original proposal._\n"
    preamble += " [ [Return to the latest version][latest] ]\n\n"
    source_format = orig_metadata.get("format", "markdown")
    if source_format == "markdown":
        annotated_text = preamble + source_text + "\n" + revisions_refs
        formatted_text = markdown.markdown(annotated_text, extensions = markdown_extensions)
    else:
        formatted_text = markdown.markdown(preamble + revisions_refs)
        formatted_text += "\n\n"
        formatted_text += '<pre class="proposal">\n' + html.escape(source_text) + '</pre>\n'
    dest_rev_file = os.path.join(dest_dir, f"{basename}-orig{ext}")
    generate_html(template, formatted_text, metadata, dest_rev_file)

    # Generate diff output and HTML for each later revision.
    for i in range(nrevisions):
        prev_source_text = source_text
        prev_rev_date = rev_date

        # Get the contents of the revision.
        if i + 1 >= nrevisions:
            source_text = latest_source_text
            rev_date = latest_rev_date
        else:
            git_hash = git_hashes[i+1]
            cmd = ["git", "show", f"{git_hash}:{source_file}"]
            with subprocess.Popen(cmd, encoding="UTF-8", stdout=subprocess.PIPE) as proc:
                rev_metadata = read_metadata(proc.stdout)
                source_text = proc.stdout.read()
            rev_date = rev_metadata.get('revised-date', revisions_list[i+1])
        metadata['revised-date'] = rev_date

        # Generate HTML for the revision.
        if i + 1 < nrevisions:
            preamble = f"_This is the {rev_date} version of the proposal._\n"
            preamble += f" [ [Compare with previous version][diff{i+1}] ]\n"
            preamble += " [ [Return to the latest version][latest] ]\n\n"
            source_format = rev_metadata.get("format", "markdown")
            if source_format == "markdown":
                annotated_text = preamble + source_text + "\n" + revisions_refs
                formatted_text = markdown.markdown(annotated_text, extensions = markdown_extensions)
            else:
                formatted_text = markdown.markdown(preamble + revisions_refs)
                formatted_text += "\n\n"
                formatted_text += '<pre class="proposal">\n' + html.escape(source_text) + '</pre>\n'
            dest_rev_file = os.path.join(dest_dir, f"{basename}-r{i+1}{ext}")
            generate_html(template, formatted_text, metadata, dest_rev_file)

        # Compare with previous and generate HTML for the differences.
        if i + 1 >= nrevisions:
            rev_date = "latest"
        preamble = f"_Comparing {prev_rev_date} with {rev_date}._\n"
        if i + 1 < nrevisions:
            preamble += f" [ [View this version][rev{i+1}] ]\n"
        preamble += " [ [Return to the latest version][latest] ]\n\n"
        formatted_text = markdown.markdown(preamble + revisions_refs)
        formatted_text += "\n\n"
        formatted_text += compare_source_texts(prev_source_text, source_text)
        dest_rev_file = os.path.join(dest_dir, f"{basename}-diff{i+1}{ext}")
        generate_html(template, formatted_text, metadata, dest_rev_file)
