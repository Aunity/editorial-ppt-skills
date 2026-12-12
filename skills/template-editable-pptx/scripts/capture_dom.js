(options = {}) => {
  const roots = [...document.querySelectorAll(options.selector || ".slide")]
    .filter(e => e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0);
  if (!roots.length) throw new Error("No visible slide roots matched the selector.");
  // A CSS fallback stack cannot be used as an Office typeface.
  function firstFamily(style) {
    const first = style.fontFamily.split(",")[0].trim();
    if (/^(serif|sans-serif|monospace|cursive|fantasy|system-ui|ui-.+|math|emoji|fangsong)$/i.test(first)) return null;
    return first.replace(/^["']|["']$/g, "");
  }
  return roots.map((root, index) => {
    const origin = root.getBoundingClientRect();
    const sx = origin.width / root.offsetWidth, sy = origin.height / root.offsetHeight;
    if (Math.abs(sx - sy) > .001) throw new Error("Slide root has non-uniform scaling.");
    const items = [], warnings = [];
    const box = r => ({x:(r.x-origin.x)/sx,y:(r.y-origin.y)/sy,w:r.width/sx,h:r.height/sy});
    const name = e => e.getAttribute("data-edit-name") || e.id || (typeof e.className === "string" ? e.className : e.tagName) || e.tagName;
    const warn = (el, message) => warnings.push({element:name(el),message});
    const angle = el => {
      let result = 0;
      for (let p=el; p && p!==root; p=p.parentElement) {
        const t=getComputedStyle(p).transform;
        if (t!=="none") { const m=new DOMMatrix(t); result+=Math.atan2(m.b,m.a)*180/Math.PI; }
      }
      return Math.round(result);
    };
    function walk(node) {
      if (node.nodeType === Node.TEXT_NODE) {
        if (!node.textContent.trim()) return;
        const parent=node.parentElement, st=getComputedStyle(parent);
        const rotation=angle(parent);
        if (![0,90,-90,180,-180].includes(rotation)) { warn(parent,"Text rotation requires reconstruction."); return; }
        const text=node.textContent, parts=[];
        for(let k=0;k<text.length;k++) {
          const r=document.createRange();r.setStart(node,k);r.setEnd(node,k+1);
          const q=r.getBoundingClientRect();if(!q.width||!q.height)continue;
          const b=box(q), prev=parts[parts.length-1];
          const same=prev && (rotation===0 ? Math.abs(prev.y-b.y)<1 : Math.abs(prev.x-b.x)<1);
          if(!same)parts.push({text:"",...b});
          const p=parts[parts.length-1];p.text+=text[k];
          const right=Math.max(p.x+p.w,b.x+b.w),bottom=Math.max(p.y+p.h,b.y+b.h);
          p.x=Math.min(p.x,b.x);p.y=Math.min(p.y,b.y);p.w=right-p.x;p.h=bottom-p.y;
        }
        for(const p of parts)if(p.text.trim()) {
          // Preserve non-breaking and ideographic spaces used for typesetting.
          if(st.whiteSpace==="normal")p.text=p.text.replace(/[ \t\r\n\f]+/g," ");
          items.push({type:"text",...p,font:firstFamily(st),fontSize:parseFloat(st.fontSize),fontWeight:st.fontWeight,
                      color:st.color,letterSpacing:st.letterSpacing,rotation,name:name(parent)});
        }
        return;
      }
      if(node.nodeType!==Node.ELEMENT_NODE)return;
      if(options.exclude && node.matches(options.exclude))return;
      const st=getComputedStyle(node),r=node.getBoundingClientRect();
      if(st.display==="none"||st.visibility==="hidden"||!r.width||!r.height)return;
      if(node!==root) {
        if(st.backgroundImage!=="none")warn(node,"CSS background images/gradients require reconstruction.");
        if(st.boxShadow!=="none"||st.textShadow!=="none")warn(node,"CSS shadows require explicit reconstruction or removal.");
        if(st.filter!=="none"||st.clipPath!=="none")warn(node,"CSS filters/clipping are unsupported.");
        for(const pseudo of ["::before","::after"]) {
          const ps=getComputedStyle(node,pseudo);
          if(ps.content!=="none"&&ps.content!=="normal")warn(node,"Pseudo-element "+pseudo+" requires an explicit scene item.");
        }
        const borders=["Top","Right","Bottom","Left"].map(side=>({side,width:parseFloat(st["border"+side+"Width"]),
          color:st["border"+side+"Color"],style:st["border"+side+"Style"]})).filter(b=>b.width>0&&b.style!=="none");
        if(borders.some(b=>b.style!=="solid"))warn(node,"Non-solid CSS border requires reconstruction.");
        if(st.backgroundColor!=="rgba(0, 0, 0, 0)"||borders.length) {
          if(angle(node)!==0)warn(node,"Rotated box requires reconstruction.");
          items.push({type:"box",...box(r),fill:st.backgroundColor,radius:parseFloat(st.borderRadius)||0,borders,name:name(node)});
        }
      }
      if(node.tagName.toLowerCase()==="svg") {
        const clone=node.cloneNode(true);
        const originals=[node,...node.querySelectorAll("*")], copies=[clone,...clone.querySelectorAll("*")];
        originals.forEach((el,i)=>{
          if(!["svg","g","path","rect","circle","ellipse","text","line","polygon","polyline","use"].includes(el.tagName))return;
          const cs=getComputedStyle(el);
          for(const prop of ["fill","stroke","stroke-width","stroke-linecap","stroke-linejoin","stroke-dasharray",
                             "font-size","font-weight","text-anchor","opacity","fill-opacity","stroke-opacity"])
            copies[i].setAttribute(prop,cs.getPropertyValue(prop));
        });
        clone.querySelectorAll("style").forEach(e=>e.remove());
        items.push({type:"svg",...box(r),svg:clone.outerHTML.replaceAll("currentColor",st.color),name:name(node)});
        return;
      }
      if(node.tagName==="IMG") {
        if(!node.complete||!node.naturalWidth)throw new Error("Image did not load: "+node.getAttribute("src"));
        if(!["contain","fill"].includes(st.objectFit))warn(node,"Image object-fit "+st.objectFit+" requires explicit crop handling.");
        items.push({type:"image",...box(r),src:node.currentSrc||node.src,fit:st.objectFit,alt:node.alt,name:name(node)});
        return;
      }
      for(const child of node.childNodes)walk(child);
    }
    walk(root);
    return {id:root.id||"slide-"+(index+1),source_index:[...document.querySelectorAll(options.selector||".slide")].indexOf(root),
            canvas:{width:root.offsetWidth,height:root.offsetHeight},font:firstFamily(getComputedStyle(root)),items,warnings};
  });
}
