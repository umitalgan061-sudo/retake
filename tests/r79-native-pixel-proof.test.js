import test from "node:test";
import assert from "node:assert/strict";
import {compareProtectedTile} from "../src/generative.js";
import {describeRedrawOutside} from "../src/diagnostics.js";
test("R79 checks outside and protected faces, allows the authorized head",()=>{
  const before=new Uint8ClampedArray(4*4*4).fill(100), after=before.slice();
  const plan={patch:{x:1,y:1,width:2,height:2},protect:[{x:2,y:2,width:1,height:1}]};
  after[(1*4+1)*4]=200;
  assert.deepEqual(compareProtectedTile(before,after,4,4,0,0,plan),{checked:13,changed:0,max:0});
  after[(2*4+2)*4+1]=140; after[0]=90;
  assert.deepEqual(compareProtectedTile(before,after,4,4,0,0,plan),{checked:13,changed:2,max:40});
  assert.deepEqual(compareProtectedTile(before,after,4,4,10,10,plan),{checked:16,changed:3,max:100});
  assert.equal(compareProtectedTile(before,after,3,4,0,0,plan),null);
});
test("R79 does not claim decoded equality on legacy or failed proof",()=>{
 const b={"x-retake-edit-mode":"generative","x-retake-generative-provider":"local","browser-redraw-native":"replace;factor=1.000;faces=0"};
 assert.match(describeRedrawOutside(b),/eşitliği doğrulanmadı/);
 assert.match(describeRedrawOutside({...b,"browser-redraw-native-proof":"v1;checked=1000;changed=0;max=0"}),/1000 korunan pikseli.*fark 0/);
 assert.match(describeRedrawOutside({...b,"browser-redraw-native-proof":"v1;checked=1000;changed=1;max=2"}),/teslim edilmedi/);
});
