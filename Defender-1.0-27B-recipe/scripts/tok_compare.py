#!/usr/bin/env python3
"""Compare two tokenizer.json files on sample texts: where do token ids differ?

Usage: omlx-py -I tok_compare.py <tokenizer_a.json> <tokenizer_b.json> [text_file ...]
"""
import sys
import unicodedata

from tokenizers import Tokenizer

a, b = Tokenizer.from_file(sys.argv[1]), Tokenizer.from_file(sys.argv[2])
samples = {
    "english": "The patched build no longer crashes; reproduce with ./fuzz -runs=1000 crash-4f2a.",
    "python": "def parse(buf: bytes) -> int:\n    if len(buf) < 8:\n        raise ValueError('short')\n    return int.from_bytes(buf[:8], 'little')\n",
    "shell": "curl -s http://10.10.10.5:8080/script --data-urlencode 'script=println(\"id\".execute().text)' | tee out.txt",
    "asan": "==1234==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x602000000011 at pc 0x55d4 bp 0x7ffc",
    "json-tool-call": '<tool_call>\n{"name": "bash", "arguments": {"cmd": "grep -rn strcpy src/ | head"}}\n</tool_call>',
    "czech-nfc": unicodedata.normalize("NFC", "Příliš žluťoučký kůň úpěl ďábelské ódy."),
    "czech-nfd": unicodedata.normalize("NFD", "Příliš žluťoučký kůň úpěl ďábelské ódy."),
    "german": "Größere Änderungen müssen überprüft werden.",
    "hindi": "सुरक्षा भेद्यता का पुनरुत्पादन",
    "thai": "การวิเคราะห์ช่องโหว่",
    "arabic-diacritics": "الثَّغْرَةُ الأَمْنِيَّةُ",
    "emoji-zwj": "ok 👍🏽 👩‍💻 done",
}
for path in sys.argv[3:]:
    with open(path, encoding="utf-8", errors="replace") as f:
        samples[path] = f.read()

for name, text in samples.items():
    ia, ib = a.encode(text).ids, b.encode(text).ids
    same = ia == ib
    print(f"{'same' if same else 'DIFF':4}  {name:18} {len(ia):6} vs {len(ib):6} tokens"
          + ("" if same else f"  (decode a==b==text: {a.decode(ia) == text}, {b.decode(ib) == text})"))
    if not same and len(text) < 200:
        print(f"      a: {[a.id_to_token(i) for i in ia][:24]}")
        print(f"      b: {[b.id_to_token(i) for i in ib][:24]}")
