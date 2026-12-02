(() => {
  const serif = 'NotoSerifSC', sans = 'PuHui-Medium', hand = 'LXGWWenKai-500', numeral = 'RobotoCondensed';
  const formats = new Intl.NumberFormat('zh-CN', {maximumFractionDigits: 4});
  const ease = t => 1 - (1 - U.clamp(t)) ** 3;
  const enter = (t, start, duration = .56) => ease((t - start) / duration);
  const boxes = new Map();

  function valueText(value) {
    return value !== 0 && Math.abs(value) < .0001 ? value.toExponential(2) : formats.format(value);
  }

  function rect(c, x, y, w, h, fill) {
    c.fillStyle = fill; c.fillRect(x, y, w, h);
  }
  function rule(c, x, y, endX, endY, color, width = 1) {
    c.beginPath(); c.moveTo(x, y); c.lineTo(endX, endY);
    c.strokeStyle = color; c.lineWidth = width; c.stroke();
  }
  function dot(c, x, y, r, color) {
    c.beginPath(); c.arc(x,y,r,0,Math.PI*2); c.fillStyle=color; c.fill();
  }
  function linear(c,x,y,endX,endY,stops) {
    const paint = c.createLinearGradient(x,y,endX,endY);
    stops.forEach(([pos,color]) => paint.addColorStop(pos,color));
    return paint;
  }
  function light(c,x,y,radius,color) {
    const g = c.createRadialGradient(x,y,0,x,y,radius);
    g.addColorStop(0,color); g.addColorStop(1,'rgba(0,0,0,0)');
    rect(c,x-radius,y-radius,radius*2,radius*2,g);
  }
  function box(x, y, w, h) { return {x, y, w, h}; }
  function type(c, text, b, {size = 24, family = sans, color, lines = 1, align = 'left',
                              middle = false, lead = 1.2, reveal = 1, stagger = false} = {}) {
    const content = String(text ?? '');
    if (!content || b.w <= 0 || b.h <= 0 || reveal <= 0) return;
    const key = JSON.stringify([content, b.w, b.h, size, family, lines, lead]);
    let layout = boxes.get(key);
    if (!layout) {
      let ceiling = Math.min(size,b.h / 1.08);
      let fit;
      for (let i = 0; i < 4; i++) {
        fit = TY.fit(c,content,b.w,ceiling,family,{maxLines:lines});
        const h = fit.size * (1.08 + (fit.lines.length - 1) * lead);
        if (h <= b.h + .1) break;
        ceiling = fit.size * b.h / h;
      }
      layout = {rows:fit.lines, size:fit.size, height:fit.size*(1.08+(fit.lines.length-1)*lead)};
      if (boxes.size >= 640) boxes.delete(boxes.keys().next().value);
      boxes.set(key,layout);
    }
    const x = align === 'right' ? b.x+b.w : align === 'center' ? b.x+b.w/2 : b.x;
    const y = b.y + (middle ? (b.h-layout.height)/2 : 0);
    c.save(); c.beginPath(); c.rect(b.x-.5,b.y-1,b.w+1,b.h+2); c.clip();
    c.font = layout.size+'px "'+family+'"'; c.textAlign = align; c.textBaseline = 'top'; c.fillStyle=color;
    layout.rows.forEach((row,i) => {
      const p = stagger && layout.rows.length > 1 ? U.clamp(reveal*1.55-.55*i/(layout.rows.length-1)) : reveal;
      c.save(); c.globalAlpha *= p;
      c.fillText(row, x, y+i*layout.size*lead+(1-p)*Math.min(25,layout.size*.36),b.w);
      c.restore();
    });
    c.restore();
  }

  function page(c) {
    const {W,H} = window.STAGE, tall = H > W;
    const scale = tall ? Math.min(W/760,H/1000) : Math.min(W/1280,H/720);
    c.scale(scale,scale);
    return {w:W/scale,h:H/scale,tall,pad:tall?48:65};
  }
  function scheme(bg, initial) {
    if (!bg) return initial;
    const p = window.MOTION_BACKGROUND.palette(bg, initial);
    return {...p,grid:PAL.alpha(p.ink,.21),quiet:PAL.alpha(p.ink,.46)};
  }
  function source(c,data,x,y,w,h,p) {
    rule(c,x,y,x+w,y,p.grid,1);
    type(c,data.source,box(x,y+8,w,h-8),{color:p.sub,size:18,lines:2});
  }

  function featured(series, trend) {
    return trend ? series.length-1 : series.reduce((best,row,i) => row.value>series[best].value?i:best,0);
  }
  function trend(c, b, series, t, p) {
    const vals=series.map(s=>s.value), low=Math.min(...vals), high=Math.max(...vals);
    const margin=(high-low)*.12 || Math.abs(high)*.12 || 1;
    const top=high+margin, bottom=low-margin;
    const x=i=>b.x+(b.w-12)*i/Math.max(1,vals.length-1)+6;
    const y=v=>b.y+18+(top-v)/(top-bottom)*(b.h-63);
    const floor=b.y+b.h-43, points=vals.map((v,i)=>[x(i),y(v)]);
    for (let i=0;i<4;i++) {
      const gy=b.y+18+(b.h-63)*i/3;
      rule(c,b.x,gy,b.x+b.w,gy,p.grid);
    }
    const progress=enter(t,.18,1.08), head=progress*(points.length-1), last=Math.floor(head);
    const shown=points.slice(0,last+1);
    if (last+1<points.length) {
      const [a,bp]=[points[last],points[last+1]], u=head-last;
      shown.push([a[0]+(bp[0]-a[0])*u,a[1]+(bp[1]-a[1])*u]);
    }
    const end=shown[shown.length-1];
    c.beginPath(); c.moveTo(shown[0][0],floor); shown.forEach(([px,py])=>c.lineTo(px,py));
    c.lineTo(end[0],floor); c.closePath();
    c.fillStyle=linear(c,0,b.y,0,floor,[[0,PAL.alpha(p.accent,.29)],[1,PAL.alpha(p.accent,.015)]]); c.fill();
    c.beginPath(); shown.forEach(([px,py],i)=>i?c.lineTo(px,py):c.moveTo(px,py));
    c.lineWidth=4; c.lineJoin='round'; c.lineCap='round'; c.strokeStyle=p.accent; c.stroke();
    points.forEach(([px,py],i)=>{
      if(i>head) return;
      dot(c,px,py,3.2,p.accent);
      if(i!==0 && i!==points.length-1) return;
      const align=i?'right':'left', w=b.w*.46, left=i?px-w:px;
      const labelY=py-27<b.y?py+9:py-27;
      type(c,valueText(vals[i]),box(left,labelY,w,25),{color:p.ink,family:numeral,size:22,align});
      type(c,series[i].label,box(left,floor+9,w,32),{color:p.sub,size:17,align,lines:2});
    });
    dot(c,end[0],end[1],9,PAL.alpha(p.accent,.24)); dot(c,end[0],end[1],4,p.accent);
  }

  function bars(c,b,series,t,p,horizontal) {
    const count=series.length, winner=featured(series,false), values=series.map(s=>s.value);
    const min=Math.min(0,...values), max=Math.max(0,...values), span=max-min || 1;
    const pick=i=>i===winner?p.accent:p.quiet;
    const progress=i=>enter(t,.15+.40*i/Math.max(1,count-1),.63);
    if(horizontal) {
      const left=b.x+b.w*.29, right=b.x+b.w*.78, row=b.h/count;
      const scale=v=>left+(v-min)/span*(right-left);
      rule(c,scale(0),b.y,scale(0),b.y+b.h,p.grid,1.3);
      series.forEach((s,i)=>{
        const y=b.y+row*i, cy=y+row*.5, end=scale(s.value*progress(i)), thick=Math.min(18,row*.32);
        type(c,s.label,box(b.x,y,b.w*.265,row),{size:Math.min(23,row*.63),color:p.ink,middle:true,lines:2});
        rect(c,Math.min(end,scale(0)),cy-thick/2,Math.abs(end-scale(0)),thick,pick(i));
        type(c,valueText(s.value),box(right+9,y,b.x+b.w-right-9,row),
          {size:Math.min(25,row*.68),family:numeral,color:p.ink,align:'right',middle:true,reveal:progress(i)});
        if(i<count-1) rule(c,b.x,y+row,b.x+b.w,y+row,p.grid,.65);
      });
      return;
    }
    const plot=box(b.x,b.y+27,b.w,b.h-85), slot=b.w/count;
    const py=v=>plot.y+(max-v)/span*plot.h;
    const zero=py(0);
    for(let j=0;j<4;j++){const y=plot.y+plot.h*j/3;rule(c,plot.x,y,plot.x+plot.w,y,p.grid);}
    rule(c,plot.x,zero,plot.x+plot.w,zero,p.sub,1.35);
    series.forEach((s,i)=>{
      const center=b.x+(i+.5)*slot, end=py(s.value*progress(i)), w=Math.min(65,slot*.55);
      rect(c,center-w/2,Math.min(end,zero),w,Math.abs(end-zero),pick(i));
      type(c,valueText(s.value),box(center-slot*.48,s.value>=0?end-27:end+3,slot*.96,25),
        {color:p.ink,size:22,family:numeral,align:'center',reveal:progress(i)});
      type(c,s.label,box(center-slot*.47,plot.y+plot.h+28,slot*.94,32),
        {color:p.sub,size:17,lines:2,align:'center'});
    });
  }
  function chart(c,b,data,t,p,horizontal=false) {
    if(data.chart==='line') trend(c,b,data.series,t,p);
    else bars(c,b,data.series,t,p,horizontal || data.series.length>7);
  }

  function photoQuote(c,data,t,{w,h,tall,pad},bg) {
    const [fx,fy] = bg.focus || [.5,.5];
    const onRight = !tall && fx < .45, onTop = tall && fy >= .55;
    const startX = onRight ? w : 0, endX = tall ? 0 : w - startX;
    const startY = tall && !onTop ? h : 0, endY = tall ? h - startY : 0;
    const shade = linear(c,startX,startY,endX,endY,[
      [0,'rgba(7,14,22,.97)'],[.34,'rgba(7,14,22,.87)'],
      [.57,'rgba(7,14,22,.54)'],[.76,'rgba(7,14,22,0)']
    ]);
    rect(c,0,0,w,h,shade);
    const width = tall ? w-2*pad : w*.43;
    const x = onRight ? w-width-pad : pad;
    const y = tall ? (onTop ? pad : h*.55) : pad*1.15;
    const titleH = tall ? h*.14 : h*.27;
    const titleSize = data.title.length <= 5 ? (tall ? 112 : 146) : (tall ? 77 : 86);
    rule(c,x,y,x+Math.min(width*.2,96)*enter(t,.05),y,'#edbc78',4);
    type(c,data.title,box(x,y+17,width,titleH),{family:serif,color:'#fff7e9',size:titleSize,
      lines:2,reveal:enter(t,0,.62),stagger:true});
    const quoteY = y+titleH+31, quoteH = tall ? h*.17 : h*.32;
    type(c,data.text,box(x,quoteY,width,quoteH),{family:serif,color:'#fff6e6',size:tall?43:39,
      lines:tall?5:6,lead:1.37,reveal:enter(t,.27,.8),stagger:true});
    const foot = tall ? quoteY+quoteH+10 : h-pad-23;
    type(c,data.source,box(x,foot,width,46),{family:sans,color:'#e9d5b5',size:17,lines:2,reveal:enter(t,.45)});
  }

  function archive(c,data,t,{w,h,tall,pad},bg) {
    if(bg?.type==='image' && data.kind==='quote') {
      photoQuote(c,data,t,{w,h,tall,pad},bg);
      return;
    }
    const p={ink:'#302921',sub:'#625345',accent:'#ad3a20',grid:'#d1c4aa',quiet:'#93806a'};
    if(!bg) {
      rect(c,0,0,w,h,linear(c,0,0,w,h,[[0,'#55261d'],[.55,'#a84c2f'],[1,'#683021']]));
    }
    const x=pad+7,y=pad*.76,sw=w-2*x,sh=h-2*y;
    c.save(); c.translate(0,15*(1-enter(t,0)));
    // Folder, backing sheet and folded paper cast three distinct physical edges.
    c.save(); c.translate(x+sw*.5,y+sh*.48); c.rotate(-.021);
    rect(c,-sw*.48,-sh*.46,sw,sh,'rgba(34,18,14,.34)');
    rect(c,-sw*.49,-sh*.48,sw,sh,'#c7a36e'); c.restore();
    c.save(); c.translate(x+sw*.49,y+sh*.54); c.rotate(.014);
    rect(c,-sw*.49,-sh*.50,sw*.99,sh*.98,'#ded0af'); c.restore();
    rect(c,x,y+9,sw,sh,'rgba(48,32,25,.27)');
    rect(c,x,y,sw,sh,linear(c,x,y,x+sw,y+sh,[[0,'#fbf4e4'],[.63,'#f5ecda'],[1,'#e9dac0']]));
    const inset=tall?29:38, ix=x+inset, iw=sw-2*inset, base=y+sh;
    // A folded corner and two binder holes locate the sheet without fictional metadata.
    const fold=32;
    c.beginPath(); c.moveTo(x+sw-fold,y); c.lineTo(x+sw,y+fold); c.lineTo(x+sw-fold,y+fold); c.closePath(); c.fillStyle='#cfbc96'; c.fill();
    rule(c,x+sw-fold,y+1,x+sw,y+fold,'#ece0c5',2);
    for(const dx of [0,19]){dot(c,ix+6+dx,y+25,4.4,'#b6a186');dot(c,ix+6+dx,y+24,3.5,'#76624e');}
    const chartShot=data.kind==='chart';
    const headY=y+(tall?67:65), footY=base-(tall?81:57);
    const leftW=tall?iw:iw*.315, colX=tall?ix:ix+leftW+49;
    const mainY=tall?y+sh*.30:headY+26, mainW=tall?iw:ix+iw-colX;
    const mainH=footY-mainY-24;
    type(c,chartShot ? data.unit : '原文摘录',box(ix,headY,leftW,35),{size:21,color:p.accent});
    type(c,data.title,box(ix,headY+48,leftW,(tall?sh*.26:sh*.43)-48),
      {size:tall?59:65,color:p.ink,family:serif,lines:tall?2:4,reveal:enter(t,.04),stagger:true});
    if(tall) rule(c,ix,mainY-18,ix+iw,mainY-18,p.accent,2);
    else rule(c,colX-23,headY,colX-23,footY-19,p.grid,1.3);
    if(chartShot) {
      chart(c,box(colX,mainY,mainW,mainH),data,t,p,true);
    } else {
      const markH=Math.min(mainH*.20,81);
      type(c,'“',box(colX,mainY,94,markH),{size:markH,color:p.accent,family:serif});
      type(c,data.text,box(colX,mainY+markH+4,mainW,mainH-markH-10),
        {size:tall?66:57,color:p.ink,family:serif,lines:tall?8:6,lead:1.35,reveal:enter(t,.20,.72),stagger:true});
    }
    source(c,data,ix,footY,iw,base-footY-8,p);
    c.restore();
  }

  function chalk(c,data,t,{w,h,tall,pad},bg) {
    const base={ink:'#f0f3e6',sub:'#bad0c3',accent:'#e7dc78',grid:'#45695c',quiet:'#89b8aa',surface:'#244637'};
    const p=scheme(bg,base);
    if(!bg) {
      rect(c,0,0,w,h,linear(c,0,0,w,h,[[0,'#173e34'],[.50,'#153b32'],[1,'#0c2623']]));
      light(c,w*.2,h*.17,w*.69,'rgba(140,184,146,.13)');
    }
    // The graph paper fades into the margin, leaving the manuscript clear.
    c.save(); c.globalAlpha=bg?.type==='image'?.20:.52;
    for(let gx=pad;gx<w-pad;gx+=32) rule(c,gx,pad*.65,gx,h-pad*.65,PAL.alpha(p.sub,.16),.85);
    for(let gy=pad*.65;gy<h-pad*.65;gy+=32) rule(c,pad,gy,w-pad,gy,PAL.alpha(p.sub,.16),.85);
    c.restore();
    if(bg?.type==='image') {
      const veil=PAL.contrast('#fff',p.ink)>PAL.contrast('#111',p.ink)?'#fff':'#121c17';
      rect(c,pad*.55,pad*.45,w-pad*1.1,h-pad*.90,PAL.alpha(veil,.80));
    }
    const iw=w-2*pad, titleY=pad*.85, titleH=tall?h*.145:h*.146;
    type(c,data.title,box(pad,titleY,iw,titleH),{family:hand,color:p.ink,size:tall?74:67,lines:2,reveal:enter(t,0)});
    const divider=titleY+titleH+12, edge=iw*enter(t,.04,.66);
    rule(c,pad,divider,pad+edge,divider-2,p.accent,2.5);
    rule(c,pad+4,divider+4,pad+edge*.24,divider+2,PAL.alpha(p.accent,.65),1);
    const footY=h-(tall?98:68), top=divider+23;
    if(data.kind==='chart') {
      type(c,data.unit,box(pad,top,iw,32),{size:22,color:p.sub,family:hand});
      chart(c,box(pad+6,top+51,iw-12,footY-top-73),data,t,p,tall);
    } else {
      const beats=data.beats || [], area=footY-top-20;
      const hasBeats=beats.length>0, beatW=tall?iw:iw*.35;
      const bx=pad+16, rowsHeight=tall?Math.min(area*.45,beats.length*83):area*.92;
      const beatSpan=(data.duration || 6)*.68/Math.max(1,beats.length);
      const active=Math.min(beats.length-1,Math.max(0,Math.floor((t-.16)/beatSpan)));
      if(hasBeats) {
        const row=rowsHeight/beats.length, hx=bx+11;
        beats.forEach((part,i)=>{
          const cy=top+row*(i+.5), show=enter(t,.16+i*beatSpan,.4);
          if(i+1<beats.length) rule(c,hx,cy,hx,cy+row*enter(t,.16+i*beatSpan,beatSpan),p.sub,1.5);
          dot(c,hx,cy,9,p.surface); dot(c,hx,cy,5.2*show,p.accent);
          type(c,part,box(hx+23,cy-row*.41,beatW-59,row*.82),
            {size:36,color:i===active?p.accent:p.sub,family:hand,lines:2,middle:true,reveal:show});
        });
      }
      const qx=hasBeats&&!tall?pad+beatW+36:pad+24;
      const qy=hasBeats&&tall?top+rowsHeight+20:top+22;
      const qh=footY-qy-24, qw=w-pad-qx-13;
      rule(c,qx-16,qy,qx-16,qy+Math.min(qh,128)*enter(t,.12),p.quiet,3);
      if(hasBeats) {
        const writing=enter(t,.16+active*beatSpan,Math.min(.50,beatSpan*.72));
        type(c,beats[active],box(qx+8,qy,qw-8,qh*.55),{size:tall?87:95,
          family:hand,color:p.ink,lines:2,middle:true,reveal:writing});
        const underlineY=qy+qh*.59;
        rule(c,qx+9,underlineY,qx+9+(qw*.28)*writing,underlineY-2,p.accent,3);
        type(c,data.text,box(qx+8,underlineY+16,qw-8,qh*.41-20),{size:32,
          family:serif,color:p.sub,lines:5,lead:1.24,reveal:enter(t,.32,.72)});
      } else {
        type(c,data.text,box(qx+8,qy,qw-8,qh),{size:tall?65:72,family:hand,color:p.ink,lines:tall?9:6,
          middle:true,lead:1.32,reveal:enter(t,.16,.78),stagger:true});
      }
    }
    source(c,data,pad,footY,iw,h-footY-14,p);
  }

  function keynote(c,data,t,{w,h,tall,pad},bg) {
    const base={ink:'#fcf8ff',sub:'#d1c3df',accent:'#f5b384',quiet:'#9e88bd',grid:'#56435e',surface:'#261a32'};
    const p=scheme(bg,base);
    if(!bg) {
      rect(c,0,0,w,h,linear(c,0,0,w,h,[[0,'#110f18'],[.52,'#24182c'],[1,'#140f22']]));
      const drift=enter(t,0,1.2);
      light(c,w*(.94-.018*drift),h*.12,w*.50,'rgba(175,95,189,.30)');
      light(c,w*.77,h*1.12,w*.46,'rgba(195,98,64,.22)');
      // A defocused stage arc stays behind the information surface.
      c.save(); c.translate(w*1.04,h*.16);c.rotate(-.54);
      for(let i=0;i<3;i++){
        c.beginPath();c.ellipse(0,0,w*(.21+i*.014),h*(.62+i*.033),0,0,Math.PI*2);
        c.lineWidth=i===0?3:1;c.strokeStyle=i===0?'rgba(218,164,191,.22)':'rgba(218,164,191,.10)';c.stroke();
      }
      c.restore();
    }
    if(bg?.type==='image'){
      const veil=PAL.contrast('#fff',p.ink)>PAL.contrast('#111',p.ink)?'#fff':'#151018';
      rect(c,0,0,w,h,linear(c,0,0,w,h,[[0,PAL.alpha(veil,.85)],[1,PAL.alpha(veil,.46)]]));
    }
    const iw=w-2*pad, header=pad*.82, titleH=tall?h*.14:h*.135, footY=h-(tall?94:63);
    rule(c,pad,header,pad+Math.min(96,iw*.15)*enter(t,0),header,p.accent,4);
    type(c,data.title,box(pad,header+18,iw,titleH),
      {color:p.ink,size:tall?57:49,lines:2,reveal:enter(t,.01),stagger:true});
    const top=header+titleH+32;
    if(data.kind==='chart') {
      const focus=data.series[featured(data.series,data.chart==='line')];
      const labelW=tall?iw:iw*.37, band=tall?(footY-top)*.35:footY-top-15;
      const heroY=tall?top:top+band*.13, numberH=tall?band*.54:band*.43;
      type(c,data.unit,box(pad,heroY,labelW,34),{size:21,color:p.sub});
      const ink=bg?p.accent:linear(c,pad,0,pad+labelW,0,[[0,'#ffdaad'],[.57,'#ffb49a'],[1,'#d69bdb']]);
      type(c,valueText(focus.value),box(pad-2,heroY+42,labelW,numberH),
        {size:tall?136:156,family:numeral,color:ink,reveal:enter(t,.07,.65),middle:true});
      type(c,focus.label,box(pad,heroY+numberH+52,labelW,Math.max(37,band*.21)),
        {size:30,color:p.ink,lines:2,reveal:enter(t,.24)});
      const sx=tall?pad:pad+labelW+40, sy=tall?top+band+12:top+11;
      const sw=w-pad-sx, sh=footY-sy-25;
      rect(c,sx,sy,sw,sh,PAL.alpha(p.surface,.86));
      const panel={...p,grid:PAL.alpha(p.ink,.19),quiet:PAL.alpha(p.ink,.52)};
      rule(c,sx,sy,sx+sw,sy,PAL.alpha(p.accent,.76),1);
      chart(c,box(sx+21,sy+25,sw-42,sh-48),data,t,panel,tall);
    } else {
      const qx=pad+(tall?14:75), y=top+14, qh=footY-y-25;
      type(c,'“',box(pad,y,101,Math.min(94,qh*.22)),{family:serif,size:95,color:p.accent});
      const markH=tall?79:24;
      type(c,data.text,box(qx,y+markH,w-pad-qx,qh-markH),{size:tall?75:82,color:p.ink,lines:tall?9:6,
        middle:true,lead:1.17,reveal:enter(t,.10,.82),stagger:true});
    }
    source(c,data,pad,footY,iw,h-footY-12,p);
  }

  const artists={archive,chalk,keynote};
  window.makeFindingScene = function(style,data) {
    return {draw(c,time,filmTime,images,previous,background) {
      c.save();
      try {artists[style](c,data,Math.max(0,time),page(c),background);}
      finally {c.restore();}
    }};
  };
})();
