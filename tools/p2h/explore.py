import sys
sys.path.append(__import__('site').getusersitepackages())
import fitz
pdf=sys.argv[1]; pno=int(sys.argv[2])
doc=fitz.open(pdf); page=doc[pno]
print('page',pno,page.rect)
d=page.get_text('dict')
for bi,b in enumerate(d['blocks']):
    if b['type']!=0:
        print('IMG block',[round(v) for v in b['bbox']]); continue
    print('BLOCK',bi,[round(v) for v in b['bbox']])
    for l in b['lines']:
        sp=[(round(s['origin'][1],1),round(s['size'],1),s['font'][:14],s['flags'],s['text']) for s in l['spans']]
        print('   L',[round(v) for v in l['bbox']],l['dir'],sp[:8])
print('drawings',len(page.get_drawings()),'images',len(page.get_image_info()))
