// FrameOps streaming check inspired by NoCodeHack camera.metrics (see CAMERA_AUDIT.md).
// Sample the actual camera after posing. Never compare across cuts or skipped frames.
function cameraGuard() {
  let lastShot, lastFrame, orientation, earlier, recent;
  return (shot, frame, q) => {
    if (!Number.isFinite(q.x+q.y+q.z+q.w)) throw Error('Invalid camera rotation at frame '+frame);
    if (lastShot !== shot || frame !== lastFrame+1) {
      earlier=recent=undefined;
    } else {
      const step=orientation.angleTo(q)*180/Math.PI;
      if (earlier !== undefined) {
        const baseline=Math.max(earlier,step);
        if (recent > 2*baseline && recent-baseline >= .1)
          throw Error('Camera rotation spike at frame '+lastFrame+' ('+recent.toFixed(3)+' deg)');
      }
      earlier=recent;
      recent=step;
    }
    orientation=q.clone();
    lastFrame=frame;
    lastShot=shot;
  };
}
