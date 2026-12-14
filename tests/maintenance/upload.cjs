// SPDX-License-Identifier: Apache-2.0
"use strict";
const assert=require("node:assert/strict");
const {Blob}=require("node:buffer");
const {createHash}=require("node:crypto");
const digest=require("../../web/digest.js");

(async()=>{
  for(const size of [0,1,2,7,55,56,57,63,64,65,118,119,120,127,128,129,2**20-1,2**20,2**20+1,2**22+63]){
    const data=Buffer.alloc(size);
    for(let j=0;j<size;j++)data[j]=(31*j)&255;
    const expected=createHash("sha256").update(data).digest("hex");
    assert.equal(await digest(new Blob([data])),expected);
  }
  console.log("Incremental upload digests agree at padding and chunk boundaries");
})().catch(()=>{process.exitCode=1});
