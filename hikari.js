/* 趴在窗口上的零光（Arcaea，Hikari (Zero)，自绘同人）。hikari-peek.webp（由 hikari-peek.png 无损转）：9 列表情 × 3 行抖线，每帧整张换，12.5 张／秒。
   眨眼只用闭眼两张、没有中间张；转眼珠时夹一张闭眼；点她或快速滚动来一阵风；鼠标停在她身上会笑；四十秒没动静就睡着。
   减少动态或 ?still 时停在第一张。 */
(()=>{
const cv=document.getElementById('peek');if(!cv)return;
const W=213,H=165,g=cv.getContext('2d'),im=new Image();cv.width=W;cv.height=H;
const OPEN=0,HALF=1,SHUT=2,LEFT=3,RIGHT=4,WIND=5,SINK=6,SMILE=7,SLEEP=8;
const q=matchMedia('(prefers-reduced-motion: reduce)'),forced=new URLSearchParams(location.search).has('still');
let vis=true,last=-1,t0=performance.now(),cur=OPEN,line=0,Q=[],gaze=OPEN,nextBlink=30,nextWind=140,ptr=null,act=performance.now(),asleep=false;
const api=window.__peek={hold:false,n:0,show(f,b=0){cur=f;line=b;g.clearRect(0,0,W,H);g.drawImage(im,f*W,b*H,W,H,0,0,W,H)},get cur(){return cur},q:()=>Q.length};
const wind=()=>{if(Q.length<3)Q.push(WIND,WIND,WIND,WIND,WIND,WIND,WIND,WIND,SINK,SINK,SINK,SINK)};
const wake=()=>{act=performance.now();if(asleep){asleep=false;Q=[SHUT,HALF,HALF,HALF,SHUT,SHUT]}};
function tick(now){
  requestAnimationFrame(tick);if(!im.naturalWidth||!vis||api.hold)return;
  if(forced||q.matches){if(last!=-2)api.show(OPEN);last=-2;return}
  const n=Math.floor((now-t0)/80);if(n==last)return;last=n;api.n++;
  if(!asleep&&now-act>40000){asleep=true;Q=[HALF,HALF,HALF,HALF,SHUT,SHUT,SHUT,SHUT,SHUT,SHUT,HALF,HALF,SHUT,SHUT,SHUT]}
  const r=cv.getBoundingClientRect(),on=ptr&&ptr[0]>r.left+r.width*.15&&ptr[0]<r.right-r.width*.15&&ptr[1]>r.top&&ptr[1]<r.bottom;
  let f=Q.length?Q.shift():null;
  if(f===null){
    if(asleep)f=SLEEP;
    else if(on)f=SMILE;
    else{
      const d=ptr?ptr[0]-r.left-r.width*.5:0,z=r.width*.6,w=d<-z?LEFT:d>z?RIGHT:OPEN;
      if(w!=gaze){gaze=w;Q.push(SHUT)}
      if(n>=nextWind){nextWind=n+130+Math.random()*120|0;wind()}
      else if(n>=nextBlink){nextBlink=n+28+Math.random()*44|0;Q.push(SHUT,SHUT);if(Math.random()<.25)Q.push(gaze,gaze,SHUT)}
      f=Q.length?Q.shift():gaze;
    }
  }
  const k=f==WIND||f==SINK?1:asleep?6:3;if(f!=cur||n%k==0)api.show(f,(line+1)%3);
}
im.onload=()=>{api.show(OPEN);requestAnimationFrame(tick)};im.src='hikari-peek.webp';
/* 触屏上手指划过是在翻页，不是在看她：不记指针（否则松手后她停在歪头、转眼的帧上，像挪了位置），快速翻页也不起风。
   点她起风放在 pointerup：翻页时浏览器发的是 pointercancel，不会误触 */
const touch=matchMedia('(pointer:coarse)');
addEventListener('pointermove',e=>{if(e.pointerType!='touch')ptr=[e.clientX,e.clientY];wake()},{passive:true});
addEventListener('pointerdown',()=>wake(),{passive:true});
addEventListener('pointerup',e=>{wake();const r=cv.getBoundingClientRect();if(e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom)wind()},{passive:true});
let ly=scrollY,lt=0;
addEventListener('scroll',()=>{const now=performance.now();wake();if(now-lt<50)return;if(!touch.matches&&lt&&Math.abs(scrollY-ly)/(now-lt)>3.5)wind();ly=scrollY;lt=now},{passive:true});
new IntersectionObserver(e=>{vis=e[e.length-1].isIntersecting}).observe(cv);
/* 手不挡窗口标题：垂下的手臂从第 55 格起，会压到标题时整个往右挪；睡着时垂得更左，那时标题盖在上面 */
const lab=document.getElementById('t-about');
if(lab){lab.style.position='relative';lab.style.zIndex=3;
  const clear=()=>{const d=lab.offsetLeft+lab.offsetWidth+4-(cv.offsetLeft+55*cv.offsetWidth/W);cv.style.translate=d>0?Math.ceil(d)+'px':''};
  const ro=new ResizeObserver(clear);ro.observe(lab);ro.observe(cv);addEventListener('resize',clear);clear()}
})();
