const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const s=fs.readFileSync('index.html','utf8');
const orig=s.split('// BEGIN OBSERVED MODEL')[1].split('// END OBSERVED MODEL')[0];
const model=s.split('// BEGIN PROJECTION MODEL')[1].split('// END PROJECTION MODEL')[0];
vm.runInNewContext(orig+model+`
assert.equal(projectedTeam(60,[]),60);
assert.ok(projectedTeam(60,[{runs:8,allowed:0}])>60);
assert.ok(projectedTeam(60,[{runs:0,allowed:8}])<60);
assert.equal(observedTeam([{runs:8,allowed:0}]),null);
assert.equal(projectedTeam(null,[]),null);
assert.equal(projection(80,null,0,100),80);
assert.equal(projection(null,null,0,100),null);
assert.equal(projection(80,40,100,100),60);
assert.equal(projectedRanks([{id:'a',score:null,projected:60},{id:'b',score:80,projected:50}]).a.rank,1);
assert.equal(lean(50,49),'Even rating matchup');
assert.equal(lean(50,null),'Insufficient evidence');
assert.equal(Object.keys(preseasonTeam).length,9);
`,{assert});
console.log('12 dynamic projection checks passed');

// Dynamic player qualification using synthetic reconciled game rows only.
const player=s.slice(s.indexOf("function playerPerformance("),s.indexOf("function performanceBar("));
vm.runInNewContext(orig+model+s.split('\n').filter(l=>l.startsWith('function scopedRows(')).join('\n')+'\n'+player+`
const $=()=>({value:"overall"}),allGames={as_of:'2027-04-01'};
const playerFacts={as_of:allGames.as_of,coverage:{},players:{}};
const provisionalPlayer={};
for(const role of ['pitching','batting']){
 const key=Object.keys(playerOrigins).find(k=>k.endsWith(':'+role)&&playerOrigins[k]==='precollege');
 if(!key)continue;
 const [team,id]=key.split(':'),title=role==='pitching'?'Pitchers':'Fielders';
 const measure=()=>playerPerformance(team,id,title);
 const prior=preseasonPlayer[key];
 assert.equal(measure().projected,prior);
 const c=playerFacts.coverage[team]={boxes:5,finals:5,unlinked_rows:0};
 const rows=[];
 playerFacts.players[team+':'+id]={[role]:rows};
 const line=role==='pitching'?{outs:9,ER:0,R:0,H:1,BB:0,SO:5}:{AB:5,BB:1,H:3,SO:0};
 for(let i=1;i<=4;i++)rows.push({stats:line,date:'2027-03-0'+i});
 assert.equal(measure().score,null);
 rows.push({stats:line,date:'2027-03-05'});
 c.unlinked_rows=1;assert.equal(measure().score,null);c.unlinked_rows=0;
 const first=measure();
 assert.ok(first.score>first.projected&&first.projected>prior);
 for(let i=6;i<=9;i++)rows.push({stats:line,date:'2027-03-0'+i});
 c.boxes=c.finals=9;
 const more=measure();
 assert.ok((more.projected-prior)/(more.score-prior)>(first.projected-prior)/(first.score-prior));
 playerFacts.as_of='2027-03-31';assert.equal(measure().score,null);playerFacts.as_of=allGames.as_of;
}
`,{assert});
console.log('Role thresholds, stale feeds, incomplete identity and decreasing prior weight passed');

