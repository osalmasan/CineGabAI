# Atmosphere with believable depth

Identify wind direction, gravity, light source, focus plane and the closest object that should interrupt the effect. Preserve the real weather and location in documentary work. Never cover a continuity error with fog.

- Air perspective. Use a soft Polygon around distant ridges. Merge a sampled horizon color through slow Fast Noise at a few percent blend. Hold out foreground faces and branches. For rays streak the matte outward from an observed light gap, then mask occluders. Reject sliding haze or bright shadows.
- Dust and rain. Use sparse pEmitter through pRender on a separate branch. Set drift from observed wind and soften particles by depth. A lens droplet stays attached to the frame. Scene dust follows perspective. Track or remove it if the camera turns.
- Water or heat. Drive Displace with slow low-contrast Fast Noise, limited to the submerged region or distant hot surface. Start below a pixel of apparent displacement. Keep faces and the horizon stable. Ease through the waterline and coordinate the acoustic change with sound design. Avoid synthetic waves over real refraction.
- Reflections. Mirror only an appropriate local element, align perspective, mask to the surface and retain real surface texture. Do not invent landmarks.

Render a short moving section including occlusion boundaries. Reduce resolution only for iteration and inspect final noise and edges at delivery size. If the viewer notices a layer before the place, try the original ambient sound alone.
