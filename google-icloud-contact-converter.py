# Google iCloud Contact Converter
#
# Author: Malte Hellmeier
# License: MIT License
# Python Version: 3.X
# GitHub Repository: https://github.com/mhellmeier/Google-iCloud-Contact-Converter
#
# This version fixes two bugs that made Apple iCloud reject the generated
# file ("Could Not Import Some Contacts"):
#
# 1. The base64-encoded photo was written without a trailing line break, so
#    the following property (CATEGORIES:... or END:VCARD) was glued to the
#    base64 data, producing a structurally invalid vCard.
# 2. RFC 2426 expects lines folded at 75 octets. After conversion the base64
#    photos were single lines of up to several MB, which iCloud's parser
#    refuses. All output lines are now folded correctly.
#
# Other improvements:
# - The input and output files are read and written as UTF-8 explicitly, so
#   contact names with emoji or other non-ASCII characters survive on every
#   platform (the original used the platform default encoding).
# - New optional PART_SIZE setting splits the output into several files,
#   because icloud.com reliably fails on single vCard files larger than a
#   few MB.

import base64
import re
import requests

AREA_CODE = '+49'
contacts_filename = 'contacts'  # without file extension (should be .vcf)
PART_SIZE = 0  # contacts per output file, 0 = single file.
               # For large exports, 30 is a reliable choice for iCloud.

FOLD = 75  # maximum octets per line (RFC 2426 folding)


def read_lines(path):
    """Read the file and return a list of unfolded logical lines."""
    with open(path, 'r', encoding='utf-8', newline='') as f:
        raw = f.read().replace('\r\n', '\n')
    lines = []
    for line in raw.split('\n'):
        if line.startswith(' ') and lines:
            # continuation of the previous (folded) line
            lines[-1] += line[1:]
        elif line:
            lines.append(line)
    return lines


def fold(line):
    """Return the line as physical lines of at most FOLD octets, with
    continuation lines starting with a space (RFC 2426 folding).
    Never splits inside a UTF-8 character."""
    b = line.encode('utf-8')
    if len(b) <= FOLD:
        return [b]
    chunks = []
    while len(b) > FOLD:
        cut = FOLD
        while cut > 0 and (b[cut] & 0xC0) == 0x80:
            cut -= 1  # do not split inside a UTF-8 character
        chunks.append(b[:cut])
        b = b' ' + b[cut:]
    chunks.append(b)
    return chunks


def convert_line(line):
    """Apply the individual Google -> Apple conversions to one line."""
    line = line.replace('\\:', ':')

    # Convert leading 0 to the local area code
    for type_ in ('HOME', 'CELL', 'WORK'):
        line = line.replace('TEL;TYPE=%s:0' % type_,
                            'TEL;TYPE=%s:%s' % (type_, AREA_CODE))

    # Reformat birthdays without a year (BDAY:--MMDD)
    if line.startswith('BDAY:--'):
        birthday = line[len('BDAY:--'):]
        birthday = birthday[:2] + '-' + birthday[2:4]
        return 'BDAY;X-APPLE-OMIT-YEAR=1604:1604-' + birthday

    # Reformat birthdays with a year (BDAY:YYYYMMDD)
    if line.startswith('BDAY:') and line[len('BDAY:'):].isdigit():
        birthday = line[len('BDAY:'):]
        birthday = (birthday[:4] + '-' + birthday[4:6]
                    + '-' + birthday[6:8])
        return 'BDAY;VALUE=date:' + birthday

    # Replace the photo URL with a base64-encoded image.
    # (The original version forgot the line break after the base64 data,
    # which glued the next property to the photo line and made iCloud
    # reject the whole file.)
    if line.startswith('PHOTO:http'):
        picture_url = line[len('PHOTO:'):]
        content = requests.get(picture_url).content
        picture_base64 = base64.b64encode(content).decode('utf-8')
        return 'PHOTO;ENCODING=b;TYPE=JPEG:' + picture_base64

    return line


def write_file(path, cards):
    with open(path, 'wb') as f:
        for card in cards:
            for line in card:
                for chunk in fold(line):
                    f.write(chunk)
                    f.write(b'\r\n')


def main():
    lines = read_lines('data/' + contacts_filename + '.vcf')
    converted = [convert_line(line) for line in lines]

    # group the lines into contact cards
    cards, current = [], []
    for line in converted:
        current.append(line)
        if line == 'END:VCARD':
            cards.append(current)
            current = []
    if current:
        cards.append(current)

    if not PART_SIZE:
        path = 'data/' + contacts_filename + '_converted.vcf'
        write_file(path, cards)
        print('Wrote %d contacts to %s' % (len(cards), path))
    else:
        number = 0
        for start in range(0, len(cards), PART_SIZE):
            number += 1
            path = 'data/%s_part%02d.vcf' % (contacts_filename, number)
            part = cards[start:start + PART_SIZE]
            write_file(path, part)
            print('Wrote %d contacts to %s' % (len(part), path))


if __name__ == '__main__':
    main()
