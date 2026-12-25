"""CPU-only rotation fixtures using the actual browser guard."""
import subprocess
import unittest
from pathlib import Path


class CameraGuardTests(unittest.TestCase):
    def test_rotation(self):
        import shutil
        node = shutil.which("node")
        try:
            import playwright
            local = Path(playwright.__file__).parent / "driver/node.exe"
            if local.exists():
                node = local
        except ImportError:
            pass
        if not node:
            self.skipTest("Node unavailable")
        guard = Path(__file__).resolve().parents[1] / "scripts/stick-camera-check.js"
        fixtures = """
const assert=require('node:assert/strict');
function sample(angles,cut=-1,gap=-1){
 const check=cameraGuard();
 angles.forEach((deg,i)=>{
   const a=deg*Math.PI/360;
   check(i>=cut,i+(gap>=0&&i>=gap?1:0),{
     x:0,y:Math.sin(a),z:0,w:Math.cos(a),
     clone(){return this},
     angleTo(b){return 2*Math.acos(Math.min(1,Math.abs(this.y*b.y+this.w*b.w)))}
   });
 });
}
assert.throws(()=>sample([0,.2,.4,5.4,5.6]),/spike at frame 3/);
assert.throws(()=>sample([0,NaN]),/Invalid camera/);
sample([0,.2,.4,5.4,5.6],3);
sample([0,.2,.4,5.4,5.6],-1,3);
sample([0,0,.04,.04]);
sample([0,2,4,6,8]);
sample([359,360,1,2]);
sample([0,.2,.5,.7]);
"""
        subprocess.run([str(node), "-e", guard.read_text()+fixtures], check=True, timeout=10)
        kit=(guard.parent/"kit.mjs").read_text()
        self.assertIn("window.auditFrame(f)",kit)
        self.assertIn("'stick-camera-check'",kit)
        self.assertIn("checkCamera(active,frame,camera.quaternion)",(guard.parent/"stick.js").read_text())
