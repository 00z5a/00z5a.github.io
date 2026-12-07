import sys,re
sys.path.append(__import__('site').getusersitepackages())
import fitz
pdf=sys.argv[1]
doc=fitz.open(pdf)
print(pdf,len(doc),'pages',doc[0].rect)
cap=re.compile(r'^(Figure|Fig\.|Table|TABLE|Algorithm|Listing)\s*([0-9]+|[IVX]+)[.:]?')
for i,p in enumerate(doc):
    dr=p.get_drawings(); im=p.get_image_info()
    caps=[]
    for b in p.get_text('dict')['blocks']:
        if b['type']!=0: continue
        for l in b['lines']:
            t=''.join(s['text'] for s in l['spans']).strip()
            if cap.match(t): caps.append(t[:34]+'@%d'%l['bbox'][1])
    print(i+1,'dr',len(dr),'im',len(im),caps)
