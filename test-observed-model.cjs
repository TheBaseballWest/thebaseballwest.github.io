const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('index.html','utf8').split('// BEGIN OBSERVED MODEL')[1].split('// END OBSERVED MODEL')[0];
const code=source+`
const rows=Array.from({length:5},(_,i)=>({date:'2027-03-0'+(i+1),runs:7,allowed:2}));
assert.equal(observedTeam(rows.slice(0,4)),null);
assert.ok(observedTeam(rows)>50);
assert.ok(observedTeam(rows.map(r=>({...r,runs:2,allowed:7})))<50);
assert.equal(observedTeam(rows.map(r=>({...r,runs:2,allowed:2}))),50);
assert.equal(observedPlayer([{stats:{AB:24,H:10,BB:2,SO:3}}],'batting'),null);
assert.ok(observedPlayer([{stats:{AB:30,H:15,BB:6,SO:3}}],'batting')>50);
assert.equal(observedPlayer([{stats:{outs:44,H:3,R:2,ER:2,BB:2,SO:20}}],'pitching'),null);
assert.ok(observedPlayer([{stats:{outs:45,H:5,R:2,ER:2,BB:2,SO:20}}],'pitching')>50);
assert.equal(rankScores([{id:'b',score:80},{id:'a',score:80},{id:'c',score:null}]).b.rank,1);
assert.equal(Object.keys(rankScores([{id:'a',score:null}])).length,0);
assert.equal(scoreHistory(rows,observedTeam).length,1);
assert.equal(momentum(scoreHistory(rows,observedTeam)),'—');
`;vm.runInNewContext(code,{assert});console.log('12 observed ranking checks passed');
