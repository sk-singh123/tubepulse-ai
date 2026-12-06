import test from 'node:test';
import assert from 'node:assert/strict';
import {videoId} from './url.js';
test('normal, Shorts, shortened and SPA URL changes',()=>{
  for(const u of ['https://www.youtube.com/watch?v=abcdefghijk','https://youtube.com/shorts/abcdefghijk','https://youtu.be/abcdefghijk?t=2'])assert.equal(videoId(u),'abcdefghijk');
  assert.equal(videoId('https://youtube.com/watch?v=lmnopqrstuv'),'lmnopqrstuv');
});
test('reject invalid and lookalike origins',()=>{for(const u of ['https://youtube.com.evil.test/watch?v=abcdefghijk','javascript:alert(1)','https://youtube.com/watch?v=bad'])assert.equal(videoId(u),null);});
