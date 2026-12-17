The face mesh and texture in this directory were generated locally from the
android reference image supplied for this project, using
face-to-blendshape-3d by Artur Wyroslak:
https://github.com/arturwyroslak/face-to-blendshape-3d

The generator's source code is MIT-licensed. Only the generated facial surface
and its reference-image texture are included here; its sample head model is
not included. The generated mesh has 478 vertices and a limited set of useful
morph targets, so its speech animation is an approximation rather than a full
production facial rig.

The HUD uses `img_20261212.glb`, supplied by the user. Its embedded base-color
texture is sampled onto the mesh, and the OpenGL renderer adds procedural
eyelid closure and a jaw pose driven by the audio viseme schedule. The mouth
uses only the supplied mesh; no artificial teeth are added. The GLB has no
skin, animation, or morph targets, so facial motion is procedural.
`white_mesh.glb` is an earlier user-supplied model and is not the active HUD
face.
