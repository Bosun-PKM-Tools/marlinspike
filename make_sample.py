#!/usr/bin/env python3
"""Generate a synthetic .enex file demonstrating Evernote's content patterns."""
import base64
import hashlib
import struct
import zlib
from pathlib import Path

# ── Build a tiny valid PNG (1x1 red pixel) so en-media references work ────────
def make_png() -> bytes:
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)  # 1x1, RGB
    raw = b"\x00\xff\x00\x00"  # filter byte + RGB red
    idat = zlib.compress(raw)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")

def make_pdf_stub() -> bytes:
    return (b"%PDF-1.4\n%fake-pdf-for-demo\n"
            b"1 0 obj<</Type/Catalog>>endobj\ntrailer<<>>\n%%EOF\n")

png_bytes = make_png()
png_b64 = base64.b64encode(png_bytes).decode()
png_md5 = hashlib.md5(png_bytes).hexdigest()

pdf_bytes = make_pdf_stub()
pdf_b64 = base64.b64encode(pdf_bytes).decode()
pdf_md5 = hashlib.md5(pdf_bytes).hexdigest()

# Two GUIDs so we can demonstrate an internal note link
GUID_A = "11111111-2222-3333-4444-555555555555"
GUID_B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

ENEX = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20251215T120000Z" application="Evernote" version="10.0">

<note>
<title>Rocket Launch Photography Notes</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
<en-note>
<h1>Long Lens Setup for SpaceX</h1>
<div>Quick reference for shooting from the press site at <b>LC-39A</b>.</div>
<h2>Gear checklist</h2>
<div><en-todo checked="true"/>600mm f/4 lens</div>
<div><en-todo checked="true"/>Sturdy tripod + gimbal head</div>
<div><en-todo checked="false"/>Sound-triggered remote</div>
<div><en-todo checked="false"/>Spare batteries (cold weather drains fast)</div>
<h2>Recommended settings</h2>
<table>
<tr><th>Phase</th><th>Shutter</th><th>Aperture</th><th>ISO</th></tr>
<tr><td>Pre-launch</td><td>1/250</td><td>f/8</td><td>200</td></tr>
<tr><td>Ignition</td><td>1/2000</td><td>f/5.6</td><td>400</td></tr>
<tr><td>Streak shot</td><td>30s (bulb)</td><td>f/11</td><td>100</td></tr>
</table>
<h2>Sample frame</h2>
<en-media hash="{png_md5}" type="image/png"/>
<h2>Related</h2>
<div>See also: <a href="evernote:///view/123/s1/{GUID_B}/{GUID_B}/">Press Site Logistics</a></div>
<h2>Quick exposure formula</h2>
<en-codeblock>EV = log2(N^2 / t)
# N = aperture, t = shutter seconds
# Add 1 EV per ISO doubling above 100</en-codeblock>
</en-note>]]></content>
<created>20240310T143000Z</created>
<updated>20241101T091500Z</updated>
<tag>photography</tag>
<tag>rocket launches</tag>
<tag>reference</tag>
<note-attributes>
<source-url>https://example.com/spacex-press</source-url>
<author>Alan</author>
</note-attributes>
<guid>{GUID_A}</guid>
<resource>
<data encoding="base64">{png_b64}</data>
<mime>image/png</mime>
<resource-attributes>
<file-name>sample-frame.png</file-name>
</resource-attributes>
</resource>
</note>

<note>
<title>Press Site Logistics</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
<en-note>
<h1>Cape Canaveral Press Site</h1>
<div>Logistics notes for credentialed media access.</div>
<h2>Day-of timing</h2>
<ul>
<li>Arrive at gate <b>4 hours</b> before T-0</li>
<li>Bus to remote camera site: T-3:00</li>
<li>Return for launch viewing: T-0:30</li>
</ul>
<h2>Approved badge holders only</h2>
<div><en-todo checked="false"/>Confirm credentials emailed by NASA PAO</div>
<div><en-todo checked="false"/>Print backup copy</div>
<h2>Reference doc</h2>
<en-media hash="{pdf_md5}" type="application/pdf"/>
<div>Back to <a href="evernote:///view/123/s1/{GUID_A}/{GUID_A}/">Rocket Launch Photography Notes</a>.</div>
</en-note>]]></content>
<created>20240315T100000Z</created>
<updated>20241105T143000Z</updated>
<tag>photography</tag>
<tag>logistics</tag>
<note-attributes>
<author>Alan</author>
</note-attributes>
<guid>{GUID_B}</guid>
<resource>
<data encoding="base64">{pdf_b64}</data>
<mime>application/pdf</mime>
<resource-attributes>
<file-name>nasa-press-site-map.pdf</file-name>
</resource-attributes>
</resource>
</note>

<note>
<title>Quick idea: interview series intro</title>
<content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
<en-note>
<div>Pitch angle for the blog: <i>"What does it actually take to capture humanity's loudest, brightest moments?"</i></div>
<div>Start local — Houston rodeo, regional motorsport — then scale to SpaceX, ULA, Rocket Lab launch photogs.</div>
</en-note>]]></content>
<created>20250220T080000Z</created>
<updated>20250220T080000Z</updated>
<tag>ideas</tag>
<tag>blog</tag>
</note>

</en-export>
"""

out = Path(__file__).parent / "sample" / "Photography Notes.enex"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(ENEX, encoding="utf-8")
print(f"Wrote {out} ({out.stat().st_size:,} bytes)")
