import sys
sys.path.append(__import__('site').getusersitepackages())
import fitz
pdf=sys.argv[1]; pnos=[int(x) for x in sys.argv[2].split(',')]
doc=fitz.open(pdf)
for pno in pnos:
    page=doc[pno]; print('=== page',pno+1,page.rect)
    d=page.get_text('dict')
    for bi,b in enumerate(d['blocks']):
        if b['type']!=0: print('IMG',[round(v) for v in b['bbox']]); continue
        for l in b['lines']:
            sp=l['spans']
            t=''.join(s['text'] for s in sp)
            print('b%d y%.0f x%.0f-%.0f s%.1f %s | %s'%(bi,l['bbox'][1],l['bbox'][0],l['bbox'][2],sp[0]['size'],sp[0]['font'][:12],t[:100]))
