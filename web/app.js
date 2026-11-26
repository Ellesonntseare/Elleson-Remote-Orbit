'use strict';
const $ = id => document.getElementById(id);
const canvas=$('ink'), ctx=canvas.getContext('2d');
let connected=false, drawing=false, ctrl=false, active=null, strokes=[], pointer=null;
let generation=0, controller=null, imageURL=null;
function status(message){$('state').textContent=message;}
function resize(){const r=canvas.getBoundingClientRect();const d=Math.min(devicePixelRatio||1,2);canvas.width=Math.round(r.width*d);canvas.height=Math.round(r.height*d);ctx.setTransform(d,0,0,d,0,0);}
new ResizeObserver(resize).observe($('stage'));
function mode(){canvas.classList.toggle('drawing',drawing||ctrl);$('pen').setAttribute('aria-pressed',String(drawing));$('hint').textContent=drawing?'Draw mode on · Swipe with one finger · Tap Draw again to scroll':'Computer: hold Ctrl and move to draw · Phone: tap Draw, then swipe';}
function finish(){if(active){active.ended=performance.now();active=null;}if(pointer!==null){try{canvas.releasePointerCapture(pointer);}catch{}pointer=null;}}
function point(e){const r=canvas.getBoundingClientRect();return {x:Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),y:Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))};}
let inkFramePending = false;
function scheduleInkFrame() {
  if (!inkFramePending) {
    inkFramePending = true;
    requestAnimationFrame(render);
  }
}
let nextStrokeId = 0;
function begin(e){scheduleInkFrame();finish();active={id: ++nextStrokeId, points:[point(e)],color:$('color').value,delay:Number($('fade').value),ended:null};strokes.push(active);if(strokes.length>200)strokes.shift();}
canvas.addEventListener('pointerdown',e=>{if(pointer!==null||!connected||!(drawing||e.ctrlKey)||(e.pointerType==='mouse'&&e.button!==0))return;e.preventDefault();begin(e);pointer=e.pointerId;canvas.setPointerCapture(pointer);});
canvas.addEventListener('pointermove',e=>{if(!connected||!(drawing||e.ctrlKey)){finish();return;}if(e.pointerType!=='mouse'&&e.pointerId!==pointer)return;if(!active){if(e.pointerType!=='mouse'||(!e.ctrlKey&&e.buttons!==1))return;e.preventDefault();begin(e);return;}if(pointer!==null&&pointer!==e.pointerId)return;e.preventDefault();const samples=e.getCoalescedEvents?.();for(const sample of samples?.length?samples:[e]){appendPoint(sample);}});
function appendPoint(event) {
  const sample = point(event);
  const points = active.points;
  const last = points[points.length - 1];
  if (last.x === sample.x && last.y === sample.y) return;
  if (points.length >= 20000) active.points = points.filter((_, index) => index % 2 === 0 || index === points.length - 1);
  active.points.push(sample);
}
canvas.addEventListener('pointerup', event => {
  if (pointer !== null && event.pointerId !== pointer) return;
  if (active) appendPoint(event);
  finish();
});
function cancelPointer(event) {
  if (pointer === event.pointerId) finish();
}
canvas.addEventListener('pointercancel', cancelPointer);
canvas.addEventListener('lostpointercapture', cancelPointer);canvas.addEventListener('pointerleave',()=>{if(pointer===null)finish();});
window.addEventListener('keydown',e=>{if(e.key==='Control'&&connected){ctrl=true;mode();}if(e.key==='Escape'){finish();drawing=false;mode();}});
window.addEventListener('keyup',e=>{if(e.key==='Control'){ctrl=false;finish();mode();}});
window.addEventListener('blur',()=>{ctrl=false;finish();mode();});
document.addEventListener('visibilitychange',()=>{if(document.hidden){ctrl=false;finish();mode();}});
$('pen').onclick=()=>{finish();drawing=!drawing;mode();};$('clear').onclick=()=>{finish();strokes=[];};
function render(now) {
  inkFramePending = false;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const {width, height} = canvas.getBoundingClientRect();
  strokes = strokes.filter(s => s.ended === null || now - s.ended < s.delay + 600);
  for (const stroke of strokes) {
    const t = stroke.ended === null ? 1 : Math.min(1, Math.max(0, 1 - (now - stroke.ended - stroke.delay) / 600));
    ctx.globalAlpha = t * t * (3 - 2 * t);
    ctx.strokeStyle = ctx.fillStyle = stroke.color;
    ctx.lineWidth = 3.5;
    ctx.lineJoin = ctx.lineCap = 'round';
    const points = stroke.points;
    const first = points[0];
    ctx.beginPath();
    if (points.length === 1) {
      ctx.arc(first.x * width, first.y * height, 1.75, 0, Math.PI * 2);
      ctx.fill();
    } else {
      ctx.moveTo(first.x * width, first.y * height);
      for (let i = 1; i < points.length - 1; i++) {
        const a = points[i], b = points[i + 1];
        ctx.quadraticCurveTo(a.x * width, a.y * height, (a.x + b.x) * width / 2, (a.y + b.y) * height / 2);
      }
      const last = points[points.length - 1];
      ctx.lineTo(last.x * width, last.y * height);
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;
  if (strokes.length) scheduleInkFrame();
}
async function fetchFrames(run) {
  while (connected && run === generation) {
    const start = performance.now();
    let delay = 85;
    let nextURL = null;
    const request = new AbortController();
    controller = request;
    const timeout = setTimeout(() => request.abort(), 7000);
    try {
      const response = await fetch('/frame', {cache: 'no-store', signal: request.signal});
      if (run !== generation) return;
      if (response.status === 401) {
        disconnect('Connection expired. Open the current private link from your host.');
        return;
      }
      if (!response.ok) throw new Error((await response.json()).error || 'Host unavailable');
      const blob = await response.blob();
      if (run !== generation) return;
      nextURL = URL.createObjectURL(blob);
      const frame = new Image();
      frame.src = nextURL;
      await frame.decode();
      if (run !== generation) return;
      $('screen').src = nextURL;
      if (imageURL) URL.revokeObjectURL(imageURL);
      imageURL = nextURL;
      nextURL = null;
      $('waiting').hidden = true;
      status('Connected · Live');
    } catch (error) {
      if (run !== generation) return;
      status('Reconnecting…');
      $('waiting').hidden = false;
      $('waiting').textContent = error.name === 'AbortError' ? 'Frame timed out. Reconnecting…' : error.message;
      delay = 1200;
    } finally {
      clearTimeout(timeout);
      if (nextURL) URL.revokeObjectURL(nextURL);
    }
    await new Promise(resolve => setTimeout(resolve, Math.max(0, delay - (performance.now() - start))));
  }
}
function disconnect(message='Disconnected. Open the private link on the host to connect again.'){connected=false;generation++;controller?.abort();finish();strokes=[];ctrl=false;drawing=false;mode();$('inkstate').textContent='Host ink disconnected';$('screen').removeAttribute('src');if(imageURL)URL.revokeObjectURL(imageURL);imageURL=null;$('waiting').textContent=message;$('waiting').hidden=false;status('Disconnected');reactionPicker.disabled=true;$('reactions').replaceChildren();textToggle.disabled=true;setTextEntry(false);textOverlay.replaceChildren();}
async function connect(){
  const key=new URLSearchParams(location.hash.slice(1)).get('key');
  history.replaceState(null,'',location.pathname);
  try{
    if(key){const response=await fetch('/login',{method:'POST',body:new URLSearchParams({password:key})});const info=await response.json();if(!response.ok)throw new Error(info.error);}
    else {const response=await fetch('/frame');if(response.status===401)throw new Error('Open the full private connection link shown on your host PC.');}
    connected=true;$('waiting').textContent='Waiting for the host screen…';resize();
    textToggle.disabled=false;
    reactionPicker.disabled=false;
    const run=++generation;
    fetchFrames(run);
    pollChat(run);
  }catch(error){disconnect(error.message);}
}
$('leave').onclick=async()=>{disconnect();try{await fetch('/logout',{method:'POST'});}catch{}};
$('full').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else if($('viewer').requestFullscreen)await $('viewer').requestFullscreen();else $('hint').textContent='Rotate your phone sideways for a larger screen.';}catch{$('hint').textContent='Full screen is unavailable. Rotate your phone sideways.';}};

// Synchronize normalized strokes to the host. One request at a time prevents
// stale packets from overtaking newer strokes, clears, or finger-lift events.
const inkClient=Date.now().toString(36)+Math.random().toString(36).slice(2);
let inkSequence=0, inkLastShared=null, inkStatusAt=0, inkRetryAt=0;
function inkPacket(empty=false){
  const now=performance.now();
  const visible=empty?[]:strokes.filter(s=>s.ended===null||now-s.ended<s.delay+600).slice(-60);
  const total=visible.reduce((n,s)=>n+s.points.length,0);
  return {client:inkClient,seq:++inkSequence,strokes:visible.map(s=>{
    const n=Math.min(s.points.length,2000,Math.max(1,Math.floor(12000*s.points.length/Math.max(1,total))));
    const points=Array.from({length:n},(_,i)=>{
      const p=s.points[n===1?0:Math.round(i*(s.points.length-1)/(n-1))];
      return [Math.round(p.x*100000)/100000,Math.round(p.y*100000)/100000];
    });
    return {id:s.id,points,color:s.color,delay:s.delay,age:s.ended===null?null:Math.min(10000,Math.max(0,Math.round(now-s.ended)))};
  })};
}
async function syncInk(){
  const started = performance.now();
  try{
    if(connected&&performance.now()>=inkRetryAt){
      if(strokes.length||inkLastShared!==false){
        const packet=inkPacket();
        const response=await fetch('/ink',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(packet),signal:AbortSignal.timeout(3000)});
        if(!response.ok){const info=await response.json();throw new Error(info.error||'Host ink unavailable');}
        inkLastShared=packet.strokes.length>0;
        $('inkstate').textContent='Ink is visible on the host PC';
      }else if(performance.now()>=inkStatusAt){
        inkStatusAt=performance.now()+2500;
        const response=await fetch('/ink-status',{signal:AbortSignal.timeout(3000)});
        const info=await response.json();
        if(!response.ok||!info.ready)throw new Error(info.message||'Host ink unavailable');
        $('inkstate').textContent='Ink is visible on the host PC';
      }
    }
  }catch(error){
    if(connected){$('inkstate').textContent='Host ink unavailable: '+error.message;inkRetryAt=performance.now()+2000;inkLastShared=null;}
  }finally{setTimeout(syncInk,active ? Math.max(12, 33 - (performance.now() - started)) : 80);}
}
setTimeout(syncInk,80);
window.addEventListener('pagehide',()=>{
  if(connected&&navigator.sendBeacon)navigator.sendBeacon('/ink',JSON.stringify(inkPacket(true)));
});

const textToggle = $('text-toggle');
const textEntry = $('text-entry');
const textMessage = $('text-message');
const textOverlay = $('text-overlay');
const textNotice = $('text-status');
const sendButton = $('text-send');

function setTextEntry(open) {
  textEntry.hidden = !open;
  textToggle.setAttribute('aria-expanded', String(open));
  if (open) textMessage.focus();
}

textToggle.onclick = () => setTextEntry(textEntry.hidden);

textEntry.addEventListener('submit', async event => {
  event.preventDefault();
  const message = textMessage.value;
  if (!connected || sendButton.disabled || !message.trim()) return;
  sendButton.disabled = true;
  textNotice.hidden = true;
  try {
    const body = new URLSearchParams({
      text: message,
      size: $('text-size').value,
      delay: Number($('text-duration').value),
    });
    const response = await fetch('/chat', {method: 'POST', body, signal: AbortSignal.timeout(5000)});
    if (!response.ok) throw new Error((await response.json()).error || 'Message could not be sent.');
    if (textMessage.value === message) textMessage.value = '';
  } catch (error) {
    textNotice.textContent = error.name === 'TimeoutError' ? 'Message could not be sent.' : error.message;
    textNotice.hidden = false;
  } finally {
    sendButton.disabled = false;
  }
});

const emojiChoices = new Set(['👍', '❤️', '😂', '🎉', '🔥', '👏']);
const reactionPicker = $('reaction');
reactionPicker.onchange = async () => {
  const emoji = reactionPicker.value;
  reactionPicker.value = '';
  if (!connected || !emojiChoices.has(emoji)) return;
  try {
    const response = await fetch('/chat', {method: 'POST', body: new URLSearchParams({text: emoji}), signal: AbortSignal.timeout(5000)});
    if (!response.ok) throw new Error();
  } catch {
    $('hint').textContent = 'Reaction could not be sent. Try again.';
  }
};

function showReaction(message) {
  const icon = document.createElement('span');
  icon.className = 'reaction-pop';
  icon.textContent = message.text;
  icon.style.left = (27 + 11.5 * (message.id % 5)) + '%';
  $('reactions').append(icon);
  const animation = icon.animate([
    {opacity: 1, transform: 'translateY(0) scale(.75)', offset: 0},
    {opacity: 1, transform: 'translateY(-.5em) scale(1.08)', offset: .15},
    {opacity: 1, transform: 'translateY(-1.8em) scale(1)', offset: .77},
    {opacity: 0, transform: 'translateY(-2.2em) scale(1)', offset: 1},
  ], {duration: 2600, fill: 'both', easing: 'ease-out'});
  animation.currentTime = message.age;
  animation.finished.then(() => icon.remove(), () => icon.remove());
}

function showChat(message) {
  if (emojiChoices.has(message.text)) {
    showReaction(message);
    return;
  }
  const remaining = message.delay * 1000 - message.age;
  const fade = 600;
  if (remaining <= -fade) return;
  const text = document.createElement('div');
  text.className = 'screen-message ' + message.size;
  text.textContent = message.text;
  textOverlay.append(text);
  const animation = text.animate([{opacity: Math.min(1, 1 + remaining / fade)}, {opacity: 0}], {
    delay: Math.max(0, remaining),
    duration: Math.min(fade, remaining + fade),
    easing: 'ease-in-out',
    fill: 'both',
  });
  animation.finished.then(() => text.remove(), () => text.remove());
}

async function pollChat(run) {
  let lastMessage = 0;
  while (connected && run === generation) {
    try {
      const response = await fetch('/chat?after=' + lastMessage, {signal: AbortSignal.timeout(3000)});
      if (response.ok && run === generation) {
        const messages = await response.json();
        if (run === generation) {
          for (const message of messages) {
            lastMessage = message.id;
            showChat(message);
          }
        }
      }
    } catch {
      // Screen reconnect handles connection status.
    }
    await new Promise(resolve => setTimeout(resolve, 400));
  }
}

connect();
