---
name: image-quantification
description: Count and measure objects such as nuclei or cells in a TIFF image, with quality checks first.
keywords: nucle|count (the )?(cells|objects)|segment|measure.*(image|object)|microscop
---
# Count and measure objects

1. Call `inspect_image`. Note the shape, data type and number of channels or planes.
2. Call `intensity_summary`. Saturated or nearly empty images give unreliable measurements. Say so before going on.
3. Call `preview_image` to check what is in the picture.
4. Call `measure_objects`. For touching or irregular cells, suggest `cellpose_segment` and ask first, because it writes a mask file.
5. Report the object count and size range in pixels. Convert to physical units only if the user gives the pixel size.

Watch for: objects cut by the border, merged neighbours, debris counted as objects, and a 3D or multi-channel file treated as one 2D image.
