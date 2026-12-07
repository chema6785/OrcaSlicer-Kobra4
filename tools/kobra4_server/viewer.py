"""The phone page's 3D viewer: shows the chosen model (STL, OBJ, 3MF, or one inside a ZIP) on the Kobra 4's bed
before slicing, to check its orientation and size. Plain WebGL, no libraries, so it works without internet; the page
loads it from /viewer.js.
"""

VIEWER_JS = r"""const K4View=(()=>{
const BED=260,FOV=40*Math.PI/180;
let gl=null,prog=null,cv=null,model=null,grid=null,scale=1,colour=[0.95,0.46,0.31],name='',token=0;
let yaw=-2.36,pitch=0.55,dist=500,target=[BED/2,BED/2,20],queued=false;
const $=id=>document.getElementById(id);
const info=t=>{$('vinfo').innerHTML=t};
const escH=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function hex(c){c=String(c||'').replace('#','');return c.length<6?[0.95,0.46,0.31]:[0,2,4].map(i=>parseInt(c.substr(i,2),16)/255)}

// ---- Files ----
function parseSTL(buf){const dv=new DataView(buf),len=buf.byteLength;
 const head=new TextDecoder().decode(new Uint8Array(buf,0,Math.min(len,512)));
 if(len>=84){const n=dv.getUint32(80,true);if(84+n*50===len||(84+n*50<len&&!/^\s*solid[\s\S]*facet/.test(head))){
  const out=new Float32Array(n*9);for(let i=0;i<n;i++){const o=84+i*50+12;for(let j=0;j<9;j++)out[i*9+j]=dv.getFloat32(o+j*4,true)}return out}}
 const txt=new TextDecoder().decode(buf),re=/vertex\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+([-+\d.eE]+)/g,a=[];let m;
 while((m=re.exec(txt)))a.push(+m[1],+m[2],+m[3]);return new Float32Array(a)}
function parseOBJ(txt){const v=[],out=[];
 for(const line of txt.split('\n')){const p=line.trim().split(/\s+/);
  if(p[0]==='v')v.push([+p[1],+p[2],+p[3]]);
  else if(p[0]==='f'){const idx=p.slice(1).map(x=>{const i=parseInt(x,10);return i<0?v.length+i:i-1});
   for(let k=1;k+1<idx.length;k++)for(const i of [idx[0],idx[k],idx[k+1]]){const q=v[i]||[0,0,0];out.push(q[0],q[1],q[2])}}}
 return new Float32Array(out)}
function unzip(buf){const dv=new DataView(buf),u8=new Uint8Array(buf);let e=buf.byteLength-22;
 while(e>=0&&dv.getUint32(e,true)!==0x06054b50)e--;if(e<0)throw new Error('el ZIP está dañado');
 const n=dv.getUint16(e+10,true),files={};let o=dv.getUint32(e+16,true);
 for(let i=0;i<n;i++){const nl=dv.getUint16(o+28,true),xl=dv.getUint16(o+30,true),cl=dv.getUint16(o+32,true);
  files[new TextDecoder().decode(u8.subarray(o+46,o+46+nl))]={method:dv.getUint16(o+10,true),size:dv.getUint32(o+20,true),at:dv.getUint32(o+42,true)};o+=46+nl+xl+cl}
 return {names:Object.keys(files),async read(nm){const f=files[nm],l=f.at,start=l+30+dv.getUint16(l+26,true)+dv.getUint16(l+28,true);
  const data=u8.subarray(start,start+f.size);if(f.method===0)return data.slice().buffer;
  if(f.method!==8||!window.DecompressionStream)throw new Error('este navegador no puede abrir el archivo comprimido');
  return await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()}}}
async function parse3MF(zip){const P='http://schemas.microsoft.com/3dmanufacturing/production/2015/06',docs={};
 for(const n of zip.names.filter(n=>/\.model$/i.test(n)))docs['/'+n.replace(/^\//,'').toLowerCase()]=new DOMParser().parseFromString(new TextDecoder().decode(await zip.read(n)),'application/xml');
 const keys=Object.keys(docs);if(!keys.length)throw new Error('el 3MF no tiene ningún modelo');
 const main=keys.find(k=>k==='/3d/3dmodel.model')||keys[0],out=[],tag=(el,t)=>el.getElementsByTagNameNS('*',t);
 const ID=[1,0,0,0,1,0,0,0,1,0,0,0];
 const mat=t=>{const a=String(t||'').trim().split(/\s+/).map(Number);return a.length===12&&a.every(isFinite)?a:ID};
 const mul=(a,b)=>{const r=[];for(let i=0;i<3;i++)for(let j=0;j<3;j++)r[i*3+j]=a[i*3]*b[j]+a[i*3+1]*b[3+j]+a[i*3+2]*b[6+j];
  for(let j=0;j<3;j++)r[9+j]=a[9]*b[j]+a[10]*b[3+j]+a[11]*b[6+j]+b[9+j];return r};
 const pathOf=(el,dflt)=>{const p=el.getAttributeNS(P,'path')||el.getAttribute('p:path');return p?'/'+p.replace(/^\//,'').toLowerCase():dflt};
 const find=(path,id)=>{const d=docs[path];if(!d)return null;for(const o of tag(d,'object'))if(o.getAttribute('id')===id)return o;return null};
 function emit(o,path,m,depth){if(!o||depth>8)return;const mesh=tag(o,'mesh')[0];
  if(mesh){const vs=[];for(const v of tag(mesh,'vertex'))vs.push(+v.getAttribute('x'),+v.getAttribute('y'),+v.getAttribute('z'));
   for(const t of tag(mesh,'triangle'))for(const k of ['v1','v2','v3']){const i=+t.getAttribute(k)*3,x=vs[i],y=vs[i+1],z=vs[i+2];
    out.push(x*m[0]+y*m[3]+z*m[6]+m[9],x*m[1]+y*m[4]+z*m[7]+m[10],x*m[2]+y*m[5]+z*m[8]+m[11])}
   return}
  for(const c of tag(o,'component')){const p=pathOf(c,path);emit(find(p,c.getAttribute('objectid')),p,mul(mat(c.getAttribute('transform')),m),depth+1)}}
 for(const it of tag(docs[main],'item')){const p=pathOf(it,main);emit(find(p,it.getAttribute('objectid')),p,mat(it.getAttribute('transform')),0)}
 return new Float32Array(out)}
async function parse(buf,fname){const low=fname.toLowerCase();
 if(low.endsWith('.stl'))return {tris:parseSTL(buf)};
 if(low.endsWith('.obj'))return {tris:parseOBJ(new TextDecoder().decode(buf))};
 if(low.endsWith('.3mf'))return {tris:await parse3MF(unzip(buf))};
 if(low.endsWith('.zip')){const z=unzip(buf),models=z.names.filter(n=>/\.(stl|obj|3mf)$/i.test(n)&&!n.startsWith('__MACOSX'));
  if(!models.length)return {note:z.names.some(n=>/\.(step|stp)$/i.test(n))?'Los STEP no se pueden ver antes de laminar.':'El ZIP no tiene ningún modelo que se pueda ver.'};
  const r=await parse(await z.read(models[0]),models[0]);r.from=models[0].split('/').pop();r.count=models.length;return r}
 if(/\.(step|stp)$/.test(low))return {note:'Los STEP no se pueden ver antes de laminar; mira la imagen después de «Laminar y ver».'};
 return {note:''}}

// ---- Drawing ----
function initGL(){if(gl)return true;cv=$('cv');gl=cv.getContext('webgl',{antialias:true});if(!gl)return false;
 const sh=(t,src)=>{const s=gl.createShader(t);gl.shaderSource(s,src);gl.compileShader(s);return s};
 prog=gl.createProgram();
 gl.attachShader(prog,sh(gl.VERTEX_SHADER,'attribute vec3 p;attribute vec3 n;uniform mat4 mvp;uniform float s;uniform vec3 off;varying vec3 vn;void main(){vn=n;gl_Position=mvp*vec4(p*s+off,1.0);}'));
 gl.attachShader(prog,sh(gl.FRAGMENT_SHADER,'precision mediump float;varying vec3 vn;uniform vec3 col;uniform vec3 ld;uniform float uf;void main(){if(uf>0.5){gl_FragColor=vec4(col,1.0);return;}vec3 n=normalize(vn);float d=abs(dot(n,ld));gl_FragColor=vec4(col*(0.3+0.7*d),1.0);}'));
 gl.linkProgram(prog);gl.useProgram(prog);gl.enable(gl.DEPTH_TEST);
 const g=[];for(let i=0;i<=BED;i+=10){g.push(i,0,0,i,BED,0,0,i,0,BED,i,0)}
 grid={buf:gl.createBuffer(),n:g.length/3};gl.bindBuffer(gl.ARRAY_BUFFER,grid.buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(g),gl.STATIC_DRAW);
 let pts=new Map(),last=0;
 cv.addEventListener('pointerdown',e=>{cv.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY])});
 const up=e=>{pts.delete(e.pointerId);last=0};cv.addEventListener('pointerup',up);cv.addEventListener('pointercancel',up);
 cv.addEventListener('pointermove',e=>{if(!pts.has(e.pointerId))return;const [x0,y0]=pts.get(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY]);
  if(pts.size===1){yaw-=(e.clientX-x0)*0.01;pitch=Math.max(-1.5,Math.min(1.55,pitch+(e.clientY-y0)*0.01))}
  else if(pts.size===2){const [a,b]=[...pts.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(last)dist=Math.max(20,Math.min(3000,dist*last/d));last=d}
  draw()});
 cv.addEventListener('wheel',e=>{e.preventDefault();dist=Math.max(20,Math.min(3000,dist*(e.deltaY>0?1.1:0.9)));draw()},{passive:false});
 addEventListener('resize',draw);return true}
function upload(tris){let mn=[Infinity,Infinity,Infinity],mx=[-Infinity,-Infinity,-Infinity];
 for(let i=0;i<tris.length;i+=3)for(let k=0;k<3;k++){const v=tris[i+k];if(v<mn[k])mn[k]=v;if(v>mx[k])mx[k]=v}
 const c=[(mn[0]+mx[0])/2,(mn[1]+mx[1])/2,mn[2]],pos=new Float32Array(tris.length),nor=new Float32Array(tris.length);
 for(let i=0;i<tris.length;i+=9){for(let k=0;k<9;k++)pos[i+k]=tris[i+k]-c[k%3];
  const ux=pos[i+3]-pos[i],uy=pos[i+4]-pos[i+1],uz=pos[i+5]-pos[i+2],vx=pos[i+6]-pos[i],vy=pos[i+7]-pos[i+1],vz=pos[i+8]-pos[i+2];
  let nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;const l=Math.hypot(nx,ny,nz)||1;nx/=l;ny/=l;nz/=l;
  for(let k=0;k<3;k++){nor[i+k*3]=nx;nor[i+k*3+1]=ny;nor[i+k*3+2]=nz}}
 if(model){gl.deleteBuffer(model.p);gl.deleteBuffer(model.n)}
 model={p:gl.createBuffer(),n:gl.createBuffer(),count:tris.length/3,size:[mx[0]-mn[0],mx[1]-mn[1],mx[2]-mn[2]]};
 gl.bindBuffer(gl.ARRAY_BUFFER,model.p);gl.bufferData(gl.ARRAY_BUFFER,pos,gl.STATIC_DRAW);
 gl.bindBuffer(gl.ARRAY_BUFFER,model.n);gl.bufferData(gl.ARRAY_BUFFER,nor,gl.STATIC_DRAW)}
function persp(a){const f=1/Math.tan(FOV/2),n=2,fa=8000;return [f/a,0,0,0,0,f,0,0,0,0,(fa+n)/(n-fa),-1,0,0,2*fa*n/(n-fa),0]}
function look(e,t){const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
 const nm=a=>{const l=Math.hypot(...a)||1;return a.map(x=>x/l)},dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
 const z=nm(sub(e,t)),x=nm(cr([0,0,1],z)),y=cr(z,x);return [x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,e),-dot(y,e),-dot(z,e),1]}
function mul(a,b){const r=new Array(16);for(let i=0;i<4;i++)for(let j=0;j<4;j++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+j]*b[i*4+k];r[i*4+j]=s}return r}
function draw(){if(!gl||queued)return;queued=true;requestAnimationFrame(render)}
function render(){queued=false;if(!model||$('v3d').style.display==='none')return;
 const dpr=window.devicePixelRatio||1,w=Math.round(cv.clientWidth*dpr),h=Math.round(cv.clientHeight*dpr);
 if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h}
 gl.viewport(0,0,w,h);gl.clearColor(0.12,0.16,0.22,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 const e=[target[0]+dist*Math.cos(pitch)*Math.cos(yaw),target[1]+dist*Math.cos(pitch)*Math.sin(yaw),target[2]+dist*Math.sin(pitch)];
 const mvp=mul(persp(w/h),look(e,target)),U=n=>gl.getUniformLocation(prog,n);
 const ld=[e[0]-target[0],e[1]-target[1],e[2]-target[2]+dist*0.5],l=Math.hypot(...ld);
 gl.uniformMatrix4fv(U('mvp'),false,new Float32Array(mvp));gl.uniform3f(U('ld'),ld[0]/l,ld[1]/l,ld[2]/l);
 const P=gl.getAttribLocation(prog,'p'),N=gl.getAttribLocation(prog,'n');
 gl.uniform1f(U('uf'),1);gl.uniform1f(U('s'),1);gl.uniform3f(U('off'),0,0,0);gl.uniform3f(U('col'),0.42,0.46,0.52);
 gl.disableVertexAttribArray(N);gl.vertexAttrib3f(N,0,0,1);gl.bindBuffer(gl.ARRAY_BUFFER,grid.buf);gl.enableVertexAttribArray(P);
 gl.vertexAttribPointer(P,3,gl.FLOAT,false,0,0);gl.drawArrays(gl.LINES,0,grid.n);
 gl.uniform1f(U('uf'),0);gl.uniform1f(U('s'),scale);gl.uniform3f(U('off'),BED/2,BED/2,0);gl.uniform3f(U('col'),...colour);
 gl.bindBuffer(gl.ARRAY_BUFFER,model.p);gl.vertexAttribPointer(P,3,gl.FLOAT,false,0,0);
 gl.bindBuffer(gl.ARRAY_BUFFER,model.n);gl.enableVertexAttribArray(N);gl.vertexAttribPointer(N,3,gl.FLOAT,false,0,0);
 gl.drawArrays(gl.TRIANGLES,0,model.count)}
let lastExtra='';
function describe(extra){if(!model)return;if(extra!==undefined)lastExtra=extra;extra=lastExtra;const s=model.size.map(v=>v*scale),f=v=>v.toFixed(v<10?1:0).replace('.',',');
 const big=s.some(v=>v>BED),tiny=Math.max(...s)<5;
 info(`<b>${escH(name)}</b>${extra||''}<br>Medidas: ${f(s[0])} × ${f(s[1])} × ${f(s[2])} mm (an × fondo × alto) · ${model.count/3|0} triángulos`+
  (big?`<br><span class=err>⚠️ Con esta escala no cabe en la cama (${BED} × ${BED} × ${BED} mm).</span>`:'')+
  (tiny?'<br><span class=err>⚠️ Es muy pequeño: ¿el archivo está en otra unidad (metros, pulgadas)? Sube la escala.</span>':'')+
  '<br><span class=st>Se ve tal como llega, centrado en la cama; OrcaSlicer lo colocará al laminar. Gira con un dedo y acerca con dos.</span>')}
function frame(){if(!model)return;const s=model.size.map(v=>v*scale);target=[BED/2,BED/2,s[2]/2];
 dist=Math.max(60,Math.hypot(...s)*1.5,BED*0.35)}
function view(v){({iso:()=>{yaw=-2.36;pitch=0.55},front:()=>{yaw=-Math.PI/2;pitch=0.05},side:()=>{yaw=0;pitch=0.05},top:()=>{yaw=-Math.PI/2;pitch=1.55}})[v]();frame();draw()}
async function load(getBuf,fname,sc,col){const my=++token;name=fname;scale=(+sc||100)/100;colour=hex(col);
 $('v3d').style.display='block';cv=$('cv');
 if(!initGL()){cv.style.display='none';info('Este navegador no puede mostrar el modelo en 3D.');return}
 if(!/\.(stl|obj|3mf|zip|step|stp)$/i.test(fname)){hide();return}
 cv.style.display='none';info('Cargando el modelo…');
 try{const r=await parse(await getBuf(),fname);if(my!==token)return;
  if(!r.tris){info(r.note||'');if(!r.note)hide();return}
  if(!r.tris.length)throw new Error('no tiene triángulos');
  cv.style.display='block';upload(r.tris);frame();
  describe(r.from?` · se ve «${escH(r.from)}»${r.count>1?` (el ZIP tiene ${r.count} modelos; al enviarlo los ves todos y eliges cuáles)`:''}`:'');draw()}
 catch(e){if(my===token){cv.style.display='none';info('<span class=err>No se pudo ver el modelo: '+escH(e.message||e)+'</span>')}}}
function hide(){token++;const b=$('v3d');if(b)b.style.display='none';if(model&&gl){gl.deleteBuffer(model.p);gl.deleteBuffer(model.n)}model=null}
return {showFile:(f,sc,col)=>load(()=>f.arrayBuffer(),f.name,sc,col),
 showUrl:(url,fname,sc,col)=>load(async()=>{const r=await fetch(url);if(!r.ok)throw new Error('el PC ya no tiene el archivo');return r.arrayBuffer()},fname,sc,col),
 setScale(v){scale=(+v||100)/100;if(model){describe();frame();draw()}},setColour(c){colour=hex(c);draw()},view,hide}})();
"""
