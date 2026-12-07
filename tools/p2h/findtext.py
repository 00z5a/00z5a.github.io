import sys
sys.path.append(__import__('site').getusersitepackages())
import fitz
pdf, needle = sys.argv[1], sys.argv[2]
d = fitz.open(pdf)
for i, p in enumerate(d):
    if needle in p.get_text(): print('page', i + 1)
