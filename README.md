# HydraTools

HydraTools supports Blender 4.2 LTS and Blender 5.2 LTS. Mesh and rig utilities can run on their own. XFBIN model, material, and animation-metadata tools require an enabled Blender-compatible XFBIN importer.

The goal of this addon is to help with repetitive tasks and shorten the steps needed to do them.

Current features:

Remove LOD meshes.\
-Add, remove and paint vertex colors.\
-Easily remove and add Character ID (xxxx0xt0) from bone names.\
-Apply rest pose with one click.\
-Rename bones using easy to edit bone dictionaries.\
-Mesh material replacer\
-One click XFBIN material duplicator\
-Clone creator\
-Model swapper\
-Ability to copy bone positions from another armature\
-Convert Naruto Storm rigs to an IK rig for posing and animation\
-One click solution to remove '.001', '.002' etc.. from object names

## Recent fixes and adjustments

- **Blender 5.2** — Updated vertex color tools and animation retargeting, restored the Material Tools panel, and fixed bone copying and cloned mesh rig links.
- **Remove LOD** — Deletes Blur and Shadow Groups that reference removed LOD meshes. Other groups are preserved.
- **Regular to DMG / DMG to Regular** — Updates clump names, XFBIN paths, and model and bone references while copying the existing geometry. Regular copies omit `_dmg` and `_mud` mesh variants.

# Installation

Get the addon from [Releases](https://github.com/superuser590/HydraTools/releases)

In Blender Open the `Edit` -> `Preferences` window from the menu bar, go to `Add-ons`, click on the `Install` button,\
and select the release zip you downloaded. Then, enable the script by checking the box next to it.\
If you have an older version, remove it first then install the new one.
