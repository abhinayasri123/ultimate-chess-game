@echo off
title Ultimate Chess Battle - Tests
cd /d "%~dp0"
echo === Running Python Test Suite ===
python -m pytest -v
if errorlevel 1 goto :fail

echo.
echo === Running Web JS Syntax Checks ===
node --check web\chess-core.js
if errorlevel 1 goto :fail
node --check web\ai.js
if errorlevel 1 goto :fail
node --check web\app.js
if errorlevel 1 goto :fail

echo.
echo === Running Web Engine & AI Verification ===
node -e "const assert=require('assert'), Core=require('./web/chess-core'), AI=require('./web/ai'); const b=new Core.Board(); assert.strictEqual(b.perft(1),20); assert.strictEqual(b.perft(2),400); assert.strictEqual(b.perft(3),8902); const k=new Core.Board('r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1'); assert.strictEqual(k.perft(1),48); assert.strictEqual(k.perft(2),2039); const p3=new Core.Board('8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1'); assert.strictEqual(p3.perft(1),14); assert.strictEqual(p3.perft(2),191); assert.strictEqual(p3.perft(3),2812); const m=new Core.Board('7k/8/5KQ1/8/8/8/8/8 w - - 0 1'); const mv=AI.chooseMove(m,5,1000); m.push(mv); assert.deepStrictEqual(m.outcome(),{result:'1-0',reason:'Checkmate'}); const pr=new Core.Board('4k3/P7/8/8/8/8/8/4K3 w - - 0 1'); assert.strictEqual(Core.moveUci(AI.chooseMove(pr,4,800)),'a7a8q'); console.log('ALL WEB TESTS PASSED');"
if errorlevel 1 goto :fail

echo.
echo All desktop and web tests passed!
pause
exit /b 0

:fail
echo.
echo One or more checks failed.
pause
exit /b 1
