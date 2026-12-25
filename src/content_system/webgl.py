"""Verified WebGL backend selection for local animation renders."""
import re

BACKENDS = {
    "software": ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
    "hardware": ["--use-angle=d3d11", "--enable-gpu", "--disable-software-rasterizer"],
}


def chromium_flags(backend):
    return ["--enable-webgl", *BACKENDS[backend]]


def verify_backend(backend, renderer):
    if not isinstance(renderer, str) or not renderer.strip():
        raise RuntimeError("WebGL renderer diagnostics unavailable")
    software = bool(re.search(r"swiftshader|llvmpipe|software|basic render|warp", renderer, re.I))
    if backend == "hardware" and software:
        raise RuntimeError(f"Expected hardware WebGL, received {renderer}")
    if backend == "software" and not software:
        raise RuntimeError(f"Expected software WebGL, received {renderer}")
    return renderer


WEBGL_DIAGNOSTIC = """() => {
    const canvas = document.querySelector('canvas');
    const gl = canvas.getContext('webgl2');
    if (!gl) return '';
    const extension = gl.getExtension('WEBGL_debug_renderer_info');
    return extension ? gl.getParameter(extension.UNMASKED_RENDERER_WEBGL) : '';
}"""
