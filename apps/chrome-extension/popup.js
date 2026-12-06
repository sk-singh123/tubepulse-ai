import {videoId} from './url.js';
const $ = id => document.getElementById(id);
const API = 'http://127.0.0.1:8000';
let current = null, generation = 0;
async function api(path, options = {}) {
  const r = await fetch(API + path, {...options, signal: AbortSignal.timeout(15000)});
  const data = await r.json();
  if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : data.detail?.message || 'Please check your backend configuration.');
  return data;
}
async function detect() {
  const [tab] = await chrome.tabs.query({active:true, currentWindow:true});
  const next = videoId(tab?.url || '');
  if (next !== current) { current = next; generation++; $('result').replaceChildren(); $('progress').value = 0; $('status').textContent = ''; }
  $('source').textContent = current ? 'Video: ' + current : 'Open a YouTube video, then try again.';
  $('start').disabled = !current;
}
function card(title, text) { const a = document.createElement('article'), h = document.createElement('h3'), p = document.createElement('p'); h.textContent=title;p.textContent=text;a.append(h,p);$('result').append(a); }
$('start').addEventListener('click', async () => {
  const run = ++generation;
  try {
    $('status').textContent = 'Starting analysis…';
    const job = await api('/api/analyze/video', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({video_id:current})});
    while (run === generation) {
      const data = await api('/api/jobs/' + job.id);
      if (run !== generation) break;
      $('progress').value=data.progress;
      $('status').textContent=data.error || (data.status === 'complete' ? (data.cached ? 'Saved analysis' : 'Complete for selected limit') : 'Partial analysis — more comments are being processed');
      if (data.result) {
        const r=data.result; $('result').replaceChildren();
        card(r.analysed_count + ' comments analysed', Object.entries(r.sentiment).map(([k,v]) => `${k}: ${v}`).join(' · '));
        const labels={next_video_request:'Next-video requests',problem_or_confusion:'Points of confusion',general_discussion:'Discussion'};
        card('Main intentions',Object.entries(r.intents).map(([k,v])=>`${labels[k] || k}: ${v}`).join(' · '));
        const topic=r.recommendations[0];if(topic)card('Next-video idea: ' + topic.name,topic.explanation);
        for(const [label,title] of [['question','A viewer question'],['criticism','A viewer complaint']]) { const c=r.comments.find(c=>c.intent_labels.includes(label));if(c)card(title,c.comment_text); }
        card('Model evidence',r.model + '. Confidence is not calibrated.');
      }
      if (['complete','failed','interrupted'].includes(data.status)) break;
      await new Promise(resolve=>setTimeout(resolve,1500));
    }
  } catch(e) { $('status').textContent=navigator.onLine ? 'Could not finish: ' + e.message + ' Make sure the TubePulse backend is running.' : 'You appear to be offline. Reconnect and try again.'; }
});
// Poll URL only while popup is open; covers YouTube SPA navigation without reading page content.
detect(); setInterval(detect,1000);
