import test from "node:test";
import assert from "node:assert/strict";
import {finalNativeGeometryEvidence,describeFinalNativeGeometry,redrawIdentityScope,redrawPolishEvidence} from "../src/diagnostics.js";

const native={"browser-redraw-native-output":"verified-native","browser-redraw-measurement-scope":"engine-before-browser"};

test("R92 geometry is measured on native output only",()=>{
  const evidence=finalNativeGeometryEvidence(4032,3024,1.024);
  assert.equal(evidence,"v1;size=4032x3024;scale=1.024");
  assert.match(describeFinalNativeGeometry({...native,"browser-redraw-final-geometry":evidence}),/1\.024/);
  assert.match(describeFinalNativeGeometry({...native,"browser-redraw-final-geometry":evidence}),/ArcFace nihai PNG'de ölçülmedi/);
  assert.equal(describeFinalNativeGeometry({...native,"browser-redraw-native-output":"engine-copy","browser-redraw-final-geometry":evidence}),"");
  assert.match(describeFinalNativeGeometry(native),/ölçülemedi/);
});

test("R92 invalid values and missing landmarks remain unmeasured",()=>{
  for(const [w,h] of [[0,1],[1.5,1],[10000,10000],[Infinity,1]]) assert.equal(finalNativeGeometryEvidence(w,h,1),"v1;status=unmeasured");
  for(const scale of [null,NaN,Infinity,0,-1,100]) assert.equal(finalNativeGeometryEvidence(64,64,scale),"v1;size=64x64;scale=na");
  assert.match(describeFinalNativeGeometry({...native,"browser-redraw-final-geometry":"v1;size=64x64;scale=na"}),/baş ölçeği ölçülemedi/);
});

test("R92 upstream native geometry is not copied to a polished result",()=>{
  const headers={...native,"browser-redraw-final-geometry":"v1;size=64x64;scale=1.000","browser-redraw-native-proof":"v1;checked=10;changed=0;max=0"};
  const out=redrawPolishEvidence(headers);
  assert.equal(out["browser-redraw-final-geometry"],undefined);
  assert.equal(out["browser-redraw-upstream-native-proof"],headers["browser-redraw-native-proof"]);
  assert.equal(describeFinalNativeGeometry({...headers,"browser-chain":"redraw-polish"}),"");
  assert.match(redrawIdentityScope(headers),/motor adayı/);
  assert.equal(redrawIdentityScope({}),"");
});
