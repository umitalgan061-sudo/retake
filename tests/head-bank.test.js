import test from "node:test";
import assert from "node:assert/strict";
import {HEAD_SLOTS,angularDistance,rankHeadSlots,polygonBounds,cropWindow,headColorOffsets} from "../src/head-bank.js";
test("separate 25 slots cover front, profiles, rear and pitch",()=>{assert.equal(HEAD_SLOTS.length,25);assert.equal(new Set(HEAD_SLOTS.map(s=>s.id)).size,25);assert.equal(angularDistance({yaw:180,pitch:0},{yaw:-150,pitch:0}),30);assert.equal(rankHeadSlots("rear-1",new Set(["front-1","rear-left-150","rear-2"]))[0].id,"rear-2");assert.equal(rankHeadSlots("front-2",new Set(["front-1","front-2"]))[0].id,"front-2");});
test("manual head area rejects invalid points and degenerate regions",()=>{assert.deepEqual(polygonBounds([[10,10],[50,10],[50,60],[10,60]],100,100),{x:10,y:10,w:40,h:50});for(const p of [[[0,0],[1,1],[2,2]],[[0,0],[20,20],[120,30]],[[0,0],[50,50],[100,100]]])assert.throws(()=>polygonBounds(p,100,100));assert.equal(cropWindow({x:0,y:0,w:40,h:50},100,100).side,75);});

test("local color adjustment ignores protected pixels and limits shifts",()=>{const a=new Uint8ClampedArray(400),b=new Uint8ClampedArray(400);for(let i=0;i<400;i+=4){a.set([80,100,120,255],i);b.set([200,120,100,255],i);}assert.deepEqual(headColorOffsets(a,b),[24,10,-10]);b.fill(0);assert.deepEqual(headColorOffsets(a,b),[0,0,0]);});
