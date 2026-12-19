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
