import json
import re

import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ExportHelper, ImportHelper


def selected_collection(context):
    return bpy.data.collections.get(context.scene.col_prop.collections)


def selected_armature(context):
    collection = selected_collection(context)
    if collection is not None:
        return collection.objects.get(context.scene.col_prop.armatures or "")
    return None


def add_color_layer(mesh):
    return mesh.color_attributes.new(name='Colors', type='BYTE_COLOR', domain='CORNER')


class RemoveLOD(bpy.types.Operator):
    bl_idname = "object.remove_lod"
    bl_label = "Remove LOD"
    bl_description = "Remove LOD meshes and blur and shadow groups that contain them"
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_collection(context) is not None
        
    def execute(self, context):
        
        collection = selected_collection(context)
        armature_obj = selected_armature(context)
        clump = getattr(armature_obj, 'xfbin_clump_data', None)
        if clump is None:
            self.report({'WARNING'}, "Select an XFBIN armature")
            return {'CANCELLED'}

        lod = ("_lod1", "_lod2", "lod01")

        # A NUD model can be an empty that parents several submeshes.
        remove = set()
        for obj in collection.objects:
            if obj.type in {'MESH', 'EMPTY'} and any(marker in obj.name.lower() for marker in lod):
                remove.add(obj)
                if obj.type == 'EMPTY':
                    remove.update(child for child in obj.children_recursive if child.name in collection.objects)
        # Match groups before deleting objects so their pointers are still valid.
        base_names = {model.value for model in clump.model_groups[0].models} if clump.model_groups else set()
        extra_names = set()
        extra_groups = getattr(clump, 'extra_groups', None)
        if extra_groups is not None:
            removed_names = {obj.name for obj in remove}
            for index in reversed(range(len(extra_groups))):
                group = extra_groups[index]
                model_names = set()
                for model in group.models:
                    pointer = 'object' if hasattr(model, 'object') else 'empty'
                    obj = getattr(model, pointer, None)
                    if obj in remove or model.value in removed_names:
                        break
                    model_names.add(obj.name if obj is not None else model.value)
                else:
                    extra_names.update(model_names)
                    continue

                extra_groups.remove(index)
                if clump.extra_group_index >= index:
                    clump.extra_group_index = min(clump.extra_group_index, len(extra_groups)) - 1

        for obj in remove:
            bpy.data.objects.remove(obj, do_unlink=True)

        clump.coord_flag0 = 1
        clump.coord_flag1 = 1

        #Clear model groups then add 1 model group with the correct settings
        clump.model_groups.clear()
        clump.models.clear()
        g = clump.model_groups.add()
        g.name = 'Group'
        for child in armature_obj.children:
            entries = [clump.models.add()]
            if child.name not in extra_names or child.name in base_names:
                entries.append(g.models.add())
            for model in entries:
                if hasattr(model, 'object'):
                    model.object = child
                else:
                    model.empty = child

        return {'FINISHED'}


class AddVertColors(Operator):
    bl_idname = "object.add_v_colors"
    bl_label = "Add Vertex Colors"
    bl_description = ('This button will add vertex colors to all the meshes\n'
    'in the active collection')
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_collection(context) is not None
        
    def execute(self, context):
        
        for obj in selected_collection(context).objects:
            if obj.type == 'MESH' and not obj.data.color_attributes:
                add_color_layer(obj.data)
        return {'FINISHED'}

class RemoveVertColors(Operator):
    bl_idname = "object.remove_v_colors"
    bl_label = "Clear Vertex Colors"
    bl_description = ('This button will remove all the vertex colors layers in meshes\n'
    "in the active collection")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_collection(context) is not None
        
    def execute(self, context):
        
        for obj in selected_collection(context).objects:
            if obj.type == 'MESH':
                attributes = obj.data.color_attributes
                for attribute in list(attributes):
                    attributes.remove(attribute)
        return {'FINISHED'}

class PaintVertexColors(Operator):
    bl_idname = "object.paint_v_colors"
    bl_label = "Paint Vertex Colors"
    bl_description = ('This button will change the color of the active vertex color layer\n'
    'for meshes in the active collection using the color you choose.\n\n'
    "NOTE: A vertex color layer will be added if there isn't one already")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_collection(context) is not None
        
    def execute(self, context):
        
        color = (*context.scene.col_prop.VertColorPick, 1.0)
        for obj in selected_collection(context).objects:
            if obj.type != 'MESH':
                continue
            attributes = obj.data.color_attributes
            attribute = attributes.active_color
            if attribute is None:
                attribute = attributes[0] if attributes else add_color_layer(obj.data)
            for value in attribute.data:
                value.color_srgb = color
            
        return {'FINISHED'}        



class ApplyRestPose(Operator):
    bl_idname = "object.applypose"
    bl_label = "Apply Rest Pose"
    bl_description = ('This button will Apply the current pose as rest pose')
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
        
    def execute(self, context):
        
        collections = bpy.data.collections
        colprop = bpy.context.scene.col_prop
        selected = bpy.context.selected_objects
        a_object = bpy.data.objects[colprop.armatures]
                        
        for obj in bpy.data.objects[colprop.armatures].children_recursive:
            if obj.type == 'MESH':
                mod = obj.modifiers.new(type='ARMATURE', name='ArmatureToApply')
                mod.object = bpy.data.objects[colprop.armatures]
                context.view_layer.objects.active = obj
                bpy.ops.object.modifier_apply(modifier=mod.name)

        bpy.ops.object.select_all(action='DESELECT')
        bpy.context.view_layer.objects.active = bpy.data.objects[colprop.armatures]
        bpy.ops.object.posemode_toggle()
        bpy.ops.pose.armature_apply(selected=False)
        bpy.ops.object.posemode_toggle()

        return {'FINISHED'}
        
        
class RemoveCharCode(Operator):
    bl_idname = "object.remove_char_code"
    bl_label = "Remove ID"
    bl_description = ('This button will remove character ID (XXXX0XT0) for all the bones\n'
    "Example: '2nrt00t0 spine' becomes 'Spine' this is useful for mirroring and weight painting")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
    
        
    def execute(self, context):
        colprop = bpy.context.scene.col_prop
        a_object = bpy.data.objects[colprop.armatures]
        armature = bpy.data.objects[colprop.armatures].data
        ab = bpy.data.objects[colprop.armatures].data.bones
        if len(armature.bones) < 2:
            return {"FINISHED"}
        
        char_id = a_object.data.bones[1].name
        nl = len(armature.bones[1].name)
        nc = len(armature.bones[1].name[:-4])
        filtered_bones = [
        'asianimel01', 'asianimel02', 'asianimel03', 'asianimel04','asianimel',
        'asianimer01', 'asianimer02', 'asianimer03', 'asianimer04','asianimer',
        'udeanmr01', 'udeanmr02', 'udeanmr03', 'udeanmr04', 'udeanmr',
        'udeanml01', 'udeanml02', 'udeanml03', 'udeanml04', 'udeanml']  
        
        for bone in [*a_object.data.bones]:
            if any(x in bone.name for x in filtered_bones):
                i = bone.name.find('_')
                bone.name = bone.name[i:]
            
            elif bone.name[0:nl] == char_id and len(bone.name) > nl and bone.name:
                bone.name = bone.name[nl+1:]
                #self.report({'INFO'}, f'ID:{char_id} Removed from {bone.name}')
                
        #re-sets armatures modifier object to fix a bug in blender 3.0
        '''for obj in bpy.data.objects[colprop.armatures].children_recursive:
            if obj.type == 'MESH':
                mod = [m for m in obj.modifiers if m.type == 'ARMATURE']
                mod[0].object = bpy.data.objects[colprop.armatures]'''

        return {'FINISHED'}
    
class RenameBones(Operator, ImportHelper):
    bl_idname = "object.rename_script"
    bl_label = "Rename Bones"
    bl_description = ("Rename bone names using a bone name dictionary.\n"
    "This is useful when you want to transfer rigs")
    
    filter_glob: StringProperty(
    default='*.json;',
    options={'HIDDEN'}
)


    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
        
    def execute(self, context):
        with open(self.filepath,'r') as dictionary: 
            bone_dict = json.load(dictionary)
        colprop = bpy.context.scene.col_prop
        a_object = bpy.data.objects[colprop.armatures]    
        for bone in [*a_object.data.bones]:
            if bone.name in bone_dict.keys():
                if bone_dict[bone.name] != '':
                    bone.name = bone_dict[bone.name]
        return {'FINISHED'}


class AddCharCode(Operator):
    bl_idname = "object.add_char_code"
    bl_label = "Add ID"
    bl_description = ('This button will add the character ID back after removing it')
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
        
    def execute(self, context):
        colprop = bpy.context.scene.col_prop
        a_object = bpy.data.objects[colprop.armatures]
        armature = bpy.data.objects[colprop.armatures].data
        ab = bpy.data.objects[colprop.armatures].data.bones
        if len(ab) < 2:
            return {'FINISHED'}
        char_id = a_object.data.bones[1].name
        nl = len(armature.bones[1].name)
        nc = len(armature.bones[1].name[:-4])
        filter_char_id = char_id[:4] + '_'
        filtered_bones = [
        'asianimel01', 'asianimel02', 'asianimel03', 'asianimel04','asianimel',
        'asianimer01', 'asianimer02', 'asianimer03', 'asianimer04','asianimer',
        'udeanmr01', 'udeanmr02', 'udeanmr03', 'udeanmr04', 'udeanmr',
        'udeanml01', 'udeanml02', 'udeanml03', 'udeanml04', 'udeanml']  
        #filtered_bones = [filter_char_id + x for x in filtered_bones]
        for bone in a_object.data.bones:
            filtered_bone = [x for x in filtered_bones if x in bone.name]

            if filtered_bone and bone.name.split('_')[0] == '':
                bone.name = armature.name[:4] + bone.name

            elif filtered_bone and len(bone.name.split('_')[0]) == len(armature.name):
                bone.name = armature.name[:] + "_" + bone.name

            elif bone.name[0:nl] != char_id and bone.name:
                #self.report({'INFO'}, f"ID:({char_id}) added to ({bone.name})")
                bone.name = char_id + ' ' + bone.name
        
        return {'FINISHED'}

class Blend_Mode_Opaque(Operator):
    bl_idname = "object.opaque"
    bl_label = "Set blend mode to opaque"
    bl_description = ('This button will remove all the vertex colors layers in meshes\n'
    "in the active collection")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_collection(context) is not None
        
    def execute(self, context):
        
        collections = bpy.data.collections
        colprop = bpy.context.scene.col_prop
        bpy.ops.object.select_all(action='DESELECT')
        for obj in collections[colprop.collections].objects:
            if (obj.type == 'MESH'):
                obj.hide_set(False)
                obj.select_set(True)
    
        for obj in bpy.context.selected_objects:
            bpy.context.view_layer.objects.active = obj
            bpy.context.object.active_material.blend_method = 'OPAQUE'
        return {'FINISHED'}

class StormIK(Operator):
    bl_idname = "object.ik"
    bl_label = "STORM IK"
    bl_description = ('Add IK bones and Constraints.\n'
    'WARNING: THIS WILL CAUSE YOUR MODEL TO LOOK DEFORMED IF EXPORTED AS XFBIN. THIS MUST ONLY BE USED FOR POSING AND ANIMATIONS ONLY.')
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
        
    def execute(self, context):
        
        colprop = bpy.context.scene.col_prop

        bones = ['r forearm', 'r upperarm', 'r hand', 'r finger01', 'r finger02',
        'r finger11', 'r finger12', 'r finger21', 'r finger22', 'r finger31',
        'r finger32', 'r finger41', 'r finger42', 'l forearm', 'l upperarm',
        'l hand', 'l finger01', 'l finger02', 'l finger11', 'l finger12', 'l finger21',
        'l finger22', 'l finger31', 'l finger32', 'l finger41', 'l finger42',
        'left wearnub','front wearnub', 'back wearnub', 'right wearnub', 'l calf',
        'l foot', 'l toe0', 'r calf', 'r foot', 'r toe0', 'bustnub', 'scarfnub',
        'hair_bl02', 'hair_bc03', 'hair_br02', 'hair_fl02', 'hair_fr02', 'tongue04',
        'tongue03', 'tongue02', 'spine', 'spine1', 'neck']

        armature_data = bpy.data.objects[colprop.armatures].data
        armature = bpy.data.objects[colprop.armatures]
        collection = bpy.data.collections[colprop.collections]
        
        if armature_data.name != armature.name:
            armature_data.name = armature.name


        if 'Spine IK' in armature_data.bones:
            self.report({'WARNING'}, "This armature already has Storm IK controls")
            return {'CANCELLED'}

        if len(armature_data.bones) < 2:
            self.report({'WARNING'}, "Select a Storm armature with a character ID bone")
            return {'CANCELLED'}
        prefix = armature_data.bones[1].name + ' '
        available = {bone.name.removeprefix(prefix) for bone in armature_data.bones}
        required = {'head', 'pelvis', 'spine', 'spine1'}
        limb_bones = (
            'calf', 'clavicle', 'foot', 'forearm', 'hand', 'thigh',
            'finger01', 'finger02', 'finger1', 'finger11', 'finger12',
            'finger2', 'finger21', 'finger22', 'finger3', 'finger31', 'finger32',
            'finger4', 'finger41', 'finger42', 'arm bone02', 'arm bone03',
            'arm bone04', 'arm bone05', 'arm bone06',
        )
        required.update(f'{side} {bone}' for side in ('l', 'r') for bone in limb_bones)
        missing = required - available
        if missing:
            self.report({'WARNING'}, f"Missing Storm IK bones: {', '.join(sorted(missing))}")
            return {'CANCELLED'}

        bpy.ops.object.remove_char_code()
        bpy.context.view_layer.objects.active = bpy.data.objects[colprop.armatures]
        bpy.ops.object.mode_set(mode='EDIT')
        editbone = armature_data.edit_bones

        for b in bones:
            if b in editbone and editbone[b].parent:
                editbone[b].parent.tail = editbone[b].head
                editbone[b].use_connect = True
                print(f"Connected ({b}) bone")

        #Re-Parent bones
        #------------------------------------------------------------
        editbone['l clavicle'].parent = editbone['spine1']
        editbone['r clavicle'].parent = editbone['spine1']
        editbone['l thigh'].parent = editbone['pelvis']
        editbone['r thigh'].parent = editbone['pelvis']

        #Add IK bones
        #------------------------------------------------------------
        #Head
        head = editbone.new('HeadTrack')
        head.use_deform = False
        head.head.zx = editbone['head'].head.zx
        head.head.y = -0.55
        head.tail.zx = editbone['head'].head.zx
        head.tail.y = -0.65
        #------------------------------------------------------------
        #Feet
        l_foot = editbone.new('L Foot IK')
        l_foot.use_deform = False
        l_foot.head = editbone['l foot'].head
        l_foot.tail.zx = editbone['l foot'].head.zx
        l_foot.tail.y = editbone['l foot'].head.y + 0.1
        editbone['l foot'].use_connect = False
        editbone['l foot'].parent = editbone['L Foot IK']

        r_foot = editbone.new('R Foot IK')
        r_foot.use_deform = False
        r_foot.head = editbone['r foot'].head
        r_foot.tail.zx = editbone['r foot'].head.zx
        r_foot.tail.y = editbone['r foot'].head.y + 0.1
        editbone['r foot'].use_connect = False
        editbone['r foot'].parent = editbone['R Foot IK']
        #------------------------------------------------------------
        #Knees
        l_knee = editbone.new('L Knee IK')
        l_knee.use_deform = False
        l_knee.head.zx = editbone['l calf'].head.zx
        l_knee.head.y = -0.55
        l_knee.tail.zx = editbone['l calf'].head.zx
        l_knee.tail.y = -0.65
        editbone['L Knee IK'].parent = editbone['L Foot IK']
        r_knee = editbone.new('R Knee IK')
        r_knee.use_deform = False
        r_knee.head.zx = editbone['r calf'].head.zx
        r_knee.head.y = -0.55
        r_knee.tail.zx = editbone['r calf'].head.zx
        r_knee.tail.y = -0.65
        editbone['R Knee IK'].parent = editbone['R Foot IK']
        #------------------------------------------------------------
        #Elbows
        l_elbow = editbone.new('L Elbow IK')
        l_elbow.use_deform = False
        l_elbow.head.zx = editbone['l forearm'].head.zx
        l_elbow.head.y = 0.35
        l_elbow.tail.zx = editbone['l forearm'].head.zx
        l_elbow.tail.y = 0.45

        r_elbow = editbone.new('R Elbow IK')
        r_elbow.use_deform = False
        r_elbow.head.zx = editbone['r forearm'].head.zx
        r_elbow.head.y = 0.35
        r_elbow.tail.zx = editbone['r forearm'].head.zx
        r_elbow.tail.y = 0.45
        #-------------------------------------------------------------
        #Hands
        l_hand = editbone.new('L Hand IK')
        l_hand.use_deform = False
        l_hand.head = editbone['l hand'].head
        l_hand.tail.y = editbone['l hand'].head.y
        l_hand.tail.z = editbone['l hand'].head.z + -0.05
        l_hand.tail.x = editbone['l hand'].head.x + 0.05
        editbone['l hand'].tail.x += 0.015
        editbone['l hand'].tail.z += -0.015
        editbone['L Hand IK'].roll = editbone['l hand'].roll

        r_hand = editbone.new('R Hand IK')
        r_hand.use_deform = False
        r_hand.head= editbone['r hand'].head
        r_hand.tail.y = editbone['r hand'].head.y
        r_hand.tail.z = editbone['r hand'].head.z + -0.05
        r_hand.tail.x = editbone['r hand'].head.x + -0.05
        editbone['r hand'].tail.x += -0.015
        editbone['r hand'].tail.z += -0.015
        editbone['R Hand IK'].roll = editbone['r hand'].roll
        #-------------------------------------------------------------
        #Spine

        spine = editbone.new('Spine IK')
        spine.use_deform = False
        spine.head = editbone['spine1'].head
        spine.tail.xz = editbone['spine1'].head.xz
        spine.tail.y = editbone['spine1'].head.y + 0.1

        editbone['spine1'].use_connect = False
        editbone['spine1'].parent = editbone['Spine IK']

        bpy.ops.object.editmode_toggle()
        #-------------------------------------------------------------
        #IK Constraints
        bpy.ops.object.posemode_toggle()
        posebone = bpy.data.objects[colprop.armatures].pose.bones

        l_calf_ik = posebone['l calf'].constraints.new('IK')
        l_calf_ik.target = bpy.data.objects[colprop.armatures]
        l_calf_ik.subtarget = 'L Foot IK'
        l_calf_ik.pole_target = bpy.data.objects[colprop.armatures]
        l_calf_ik.pole_subtarget = 'L Knee IK'
        l_calf_ik.pole_angle = -0.462512
        l_calf_ik.chain_count = 2

        r_calf_ik = posebone['r calf'].constraints.new('IK')
        r_calf_ik.target = bpy.data.objects[colprop.armatures]
        r_calf_ik.subtarget = 'R Foot IK'
        r_calf_ik.pole_target = bpy.data.objects[colprop.armatures]
        r_calf_ik.pole_subtarget = 'R Knee IK'
        r_calf_ik.pole_angle = 0.462512
        r_calf_ik.chain_count = 2
        #-------------------------------------------------------------
        l_forearm_ik = posebone['l forearm'].constraints.new('IK')
        l_forearm_ik.target = bpy.data.objects[colprop.armatures]
        l_forearm_ik.subtarget = 'L Hand IK'
        l_forearm_ik.pole_target = bpy.data.objects[colprop.armatures]
        l_forearm_ik.pole_subtarget = 'L Elbow IK'
        l_forearm_ik.pole_angle = -3.14159
        l_forearm_ik.chain_count = 2

        r_forearm_ik = posebone['r forearm'].constraints.new('IK')
        r_forearm_ik.target = bpy.data.objects[colprop.armatures]
        r_forearm_ik.subtarget = 'R Hand IK'
        r_forearm_ik.pole_target = bpy.data.objects[colprop.armatures]
        r_forearm_ik.pole_subtarget = 'R Elbow IK'
        r_forearm_ik.pole_angle = 3.14159
        r_forearm_ik.chain_count = 2

        #Spine
        #-------------------------------------------------------------
        spine_ik = posebone['spine'].constraints.new('IK')
        spine_ik.target = bpy.data.objects[colprop.armatures]
        spine_ik.subtarget = 'Spine IK'
        spine_ik.chain_count = 1

        #-------------------------------------------------------------
        #DampedTrack

        head_const = posebone['head'].constraints.new('DAMPED_TRACK')
        head_const.target = bpy.data.objects[colprop.armatures]
        head_const.subtarget = 'HeadTrack'

        #-------------------------------------------------------------
        #Copy Location constraints

        l_foot_const = posebone['l foot'].constraints.new('COPY_LOCATION')
        l_foot_const.target = bpy.data.objects[colprop.armatures]
        l_foot_const.subtarget = 'l calf'
        l_foot_const.head_tail = 1

        r_foot_const = posebone['r foot'].constraints.new('COPY_LOCATION')
        r_foot_const.target = bpy.data.objects[colprop.armatures]
        r_foot_const.subtarget = 'r calf'
        r_foot_const.head_tail = 1

        spine1_const = posebone['spine1'].constraints.new('COPY_LOCATION')
        spine1_const.target = bpy.data.objects[colprop.armatures]
        spine1_const.subtarget = 'spine'
        spine1_const.head_tail = 1

        #-------------------------------------------------------------
        #Copy Rotation constraints
        l_forearm_const = posebone['l hand'].constraints.new('COPY_ROTATION')
        l_forearm_const.target = bpy.data.objects[colprop.armatures]
        l_forearm_const.subtarget = 'L Hand IK'

        r_forearm_const = posebone['r hand'].constraints.new('COPY_ROTATION')
        r_forearm_const.target = bpy.data.objects[colprop.armatures]
        r_forearm_const.subtarget = 'R Hand IK'
        #-------------------------------------------------------------
        l_finger02_const = posebone['l finger02'].constraints.new('COPY_ROTATION')
        l_finger02_const.target = bpy.data.objects[colprop.armatures]
        l_finger02_const.subtarget = 'l finger01'
        l_finger02_const.use_x = False
        l_finger02_const.use_y = False
        l_finger02_const.use_z = True
        l_finger02_const.mix_mode = 'ADD'
        l_finger02_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger02_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        l_finger11_const = posebone['l finger11'].constraints.new('COPY_ROTATION')
        l_finger11_const.target = bpy.data.objects[colprop.armatures]
        l_finger11_const.subtarget = 'l finger1'
        l_finger11_const.use_x = True
        l_finger11_const.use_y = False
        l_finger11_const.use_z = False
        l_finger11_const.mix_mode = 'ADD'
        l_finger11_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger11_const.owner_space = 'LOCAL'

        l_finger12_const = posebone['l finger12'].constraints.new('COPY_ROTATION')
        l_finger12_const.target = bpy.data.objects[colprop.armatures]
        l_finger12_const.subtarget = 'l finger11'
        l_finger12_const.use_x = False
        l_finger12_const.use_y = False
        l_finger12_const.use_z = True
        l_finger12_const.mix_mode = 'ADD'
        l_finger12_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger12_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        l_finger21_const = posebone['l finger21'].constraints.new('COPY_ROTATION')
        l_finger21_const.target = bpy.data.objects[colprop.armatures]
        l_finger21_const.subtarget = 'l finger2'
        l_finger21_const.use_x = True
        l_finger21_const.use_y = False
        l_finger21_const.use_z = False
        l_finger21_const.mix_mode = 'ADD'
        l_finger21_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger21_const.owner_space = 'LOCAL'

        l_finger22_const = posebone['l finger22'].constraints.new('COPY_ROTATION')
        l_finger22_const.target = bpy.data.objects[colprop.armatures]
        l_finger22_const.subtarget = 'l finger21'
        l_finger22_const.use_x = False
        l_finger22_const.use_y = False
        l_finger22_const.use_z = True
        l_finger22_const.mix_mode = 'ADD'
        l_finger22_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger22_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        l_finger31_const = posebone['l finger31'].constraints.new('COPY_ROTATION')
        l_finger31_const.target = bpy.data.objects[colprop.armatures]
        l_finger31_const.subtarget = 'l finger3'
        l_finger31_const.use_x = True
        l_finger31_const.use_y = False
        l_finger31_const.use_z = False
        l_finger31_const.mix_mode = 'ADD'
        l_finger31_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger31_const.owner_space = 'LOCAL'

        l_finger32_const = posebone['l finger32'].constraints.new('COPY_ROTATION')
        l_finger32_const.target = bpy.data.objects[colprop.armatures]
        l_finger32_const.subtarget = 'l finger31'
        l_finger32_const.use_x = False
        l_finger32_const.use_y = False
        l_finger32_const.use_z = True
        l_finger32_const.mix_mode = 'ADD'
        l_finger32_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger32_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        l_finger41_const = posebone['l finger41'].constraints.new('COPY_ROTATION')
        l_finger41_const.target = bpy.data.objects[colprop.armatures]
        l_finger41_const.subtarget = 'l finger4'
        l_finger41_const.use_x = True
        l_finger41_const.use_y = False
        l_finger41_const.use_z = False
        l_finger41_const.mix_mode = 'ADD'
        l_finger41_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger41_const.owner_space = 'LOCAL'

        l_finger42_const = posebone['l finger42'].constraints.new('COPY_ROTATION')
        l_finger42_const.target = bpy.data.objects[colprop.armatures]
        l_finger42_const.subtarget = 'l finger41'
        l_finger42_const.use_x = False
        l_finger42_const.use_y = False
        l_finger42_const.use_z = True
        l_finger42_const.mix_mode = 'ADD'
        l_finger42_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_finger42_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        r_finger02_const = posebone['r finger02'].constraints.new('COPY_ROTATION')
        r_finger02_const.target = bpy.data.objects[colprop.armatures]
        r_finger02_const.subtarget = 'r finger01'
        r_finger02_const.use_x = False
        r_finger02_const.use_y = False
        r_finger02_const.use_z = True
        r_finger02_const.mix_mode = 'ADD'
        r_finger02_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger02_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        r_finger11_const = posebone['r finger11'].constraints.new('COPY_ROTATION')
        r_finger11_const.target = bpy.data.objects[colprop.armatures]
        r_finger11_const.subtarget = 'r finger1'
        r_finger11_const.use_x = True
        r_finger11_const.use_y = False
        r_finger11_const.use_z = False
        r_finger11_const.mix_mode = 'ADD'
        r_finger11_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger11_const.owner_space = 'LOCAL'

        r_finger12_const = posebone['r finger12'].constraints.new('COPY_ROTATION')
        r_finger12_const.target = bpy.data.objects[colprop.armatures]
        r_finger12_const.subtarget = 'r finger11'
        r_finger12_const.use_x = False
        r_finger12_const.use_y = False
        r_finger12_const.use_z = True
        r_finger12_const.mix_mode = 'ADD'
        r_finger12_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger12_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        r_finger21_const = posebone['r finger21'].constraints.new('COPY_ROTATION')
        r_finger21_const.target = bpy.data.objects[colprop.armatures]
        r_finger21_const.subtarget = 'r finger2'
        r_finger21_const.use_x = True
        r_finger21_const.use_y = False
        r_finger21_const.use_z = False
        r_finger21_const.mix_mode = 'ADD'
        r_finger21_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger21_const.owner_space = 'LOCAL'

        r_finger22_const = posebone['r finger22'].constraints.new('COPY_ROTATION')
        r_finger22_const.target = bpy.data.objects[colprop.armatures]
        r_finger22_const.subtarget = 'r finger21'
        r_finger22_const.use_x = False
        r_finger22_const.use_y = False
        r_finger22_const.use_z = True
        r_finger22_const.mix_mode = 'ADD'
        r_finger22_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger22_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        r_finger31_const = posebone['r finger31'].constraints.new('COPY_ROTATION')
        r_finger31_const.target = bpy.data.objects[colprop.armatures]
        r_finger31_const.subtarget = 'r finger3'
        r_finger31_const.use_x = True
        r_finger31_const.use_y = False
        r_finger31_const.use_z = False
        r_finger31_const.mix_mode = 'ADD'
        r_finger31_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger31_const.owner_space = 'LOCAL'

        r_finger32_const = posebone['r finger32'].constraints.new('COPY_ROTATION')
        r_finger32_const.target = bpy.data.objects[colprop.armatures]
        r_finger32_const.subtarget = 'r finger31'
        r_finger32_const.use_x = False
        r_finger32_const.use_y = False
        r_finger32_const.use_z = True
        r_finger32_const.mix_mode = 'ADD'
        r_finger32_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger32_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        r_finger41_const = posebone['r finger41'].constraints.new('COPY_ROTATION')
        r_finger41_const.target = bpy.data.objects[colprop.armatures]
        r_finger41_const.subtarget = 'r finger4'
        r_finger41_const.use_x = True
        r_finger41_const.use_y = False
        r_finger41_const.use_z = False
        r_finger41_const.mix_mode = 'ADD'
        r_finger41_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger41_const.owner_space = 'LOCAL'

        r_finger42_const = posebone['r finger42'].constraints.new('COPY_ROTATION')
        r_finger42_const.target = bpy.data.objects[colprop.armatures]
        r_finger42_const.subtarget = 'r finger41'
        r_finger42_const.use_x = False
        r_finger42_const.use_y = False
        r_finger42_const.use_z = True
        r_finger42_const.mix_mode = 'ADD'
        r_finger42_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_finger42_const.owner_space = 'LOCAL'
        #-------------------------------------------------------------
        #Arm Twist Bones
        l_twist06_const = posebone['l arm bone06'].constraints.new('COPY_ROTATION')
        l_twist06_const.target = bpy.data.objects[colprop.armatures]
        l_twist06_const.subtarget = 'l hand'
        l_twist06_const.use_x = True
        l_twist06_const.use_y = False
        l_twist06_const.use_z = False
        l_twist06_const.mix_mode = 'ADD'
        l_twist06_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_twist06_const.owner_space = 'LOCAL'
        l_twist06_const.influence = 0.8
        #-------------------------------------------------------------
        l_twist05_const = posebone['l arm bone05'].constraints.new('COPY_ROTATION')
        l_twist05_const.target = bpy.data.objects[colprop.armatures]
        l_twist05_const.subtarget = 'l arm bone06'
        l_twist05_const.use_x = True
        l_twist05_const.use_y = False
        l_twist05_const.use_z = False
        l_twist05_const.mix_mode = 'ADD'
        l_twist05_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_twist05_const.owner_space = 'LOCAL'
        l_twist06_const.influence = 0.7
        #-------------------------------------------------------------
        l_twist04_const = posebone['l arm bone04'].constraints.new('COPY_ROTATION')
        l_twist04_const.target = bpy.data.objects[colprop.armatures]
        l_twist04_const.subtarget = 'l arm bone05'
        l_twist04_const.use_x = True
        l_twist04_const.use_y = False
        l_twist04_const.use_z = False
        l_twist04_const.mix_mode = 'ADD'
        l_twist04_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_twist04_const.owner_space = 'LOCAL'
        l_twist04_const.influence = 0.65
        #-------------------------------------------------------------
        l_twist03_const = posebone['l arm bone03'].constraints.new('COPY_ROTATION')
        l_twist03_const.target = bpy.data.objects[colprop.armatures]
        l_twist03_const.subtarget = 'l arm bone04'
        l_twist03_const.use_x = True
        l_twist03_const.use_y = False
        l_twist03_const.use_z = False
        l_twist03_const.mix_mode = 'ADD'
        l_twist03_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_twist03_const.owner_space = 'LOCAL'
        l_twist03_const.influence = 0.6
        #-------------------------------------------------------------
        l_twist02_const = posebone['l arm bone02'].constraints.new('COPY_ROTATION')
        l_twist02_const.target = bpy.data.objects[colprop.armatures]
        l_twist02_const.subtarget = 'l arm bone03'
        l_twist02_const.use_x = True
        l_twist02_const.use_y = False
        l_twist02_const.use_z = False
        l_twist02_const.mix_mode = 'ADD'
        l_twist02_const.target_space = 'LOCAL_OWNER_ORIENT'
        l_twist02_const.owner_space = 'LOCAL'
        l_twist02_const.influence = 0.5
        #-------------------------------------------------------------
        r_twist06_const = posebone['r arm bone06'].constraints.new('COPY_ROTATION')
        r_twist06_const.target = bpy.data.objects[colprop.armatures]
        r_twist06_const.subtarget = 'r hand'
        r_twist06_const.use_x = True
        r_twist06_const.use_y = False
        r_twist06_const.use_z = False
        r_twist06_const.mix_mode = 'ADD'
        r_twist06_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_twist06_const.owner_space = 'LOCAL'
        r_twist06_const.influence = 0.8
        #-------------------------------------------------------------
        r_twist05_const = posebone['r arm bone05'].constraints.new('COPY_ROTATION')
        r_twist05_const.target = bpy.data.objects[colprop.armatures]
        r_twist05_const.subtarget = 'r arm bone06'
        r_twist05_const.use_x = True
        r_twist05_const.use_y = False
        r_twist05_const.use_z = False
        r_twist05_const.mix_mode = 'ADD'
        r_twist05_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_twist05_const.owner_space = 'LOCAL'
        r_twist06_const.influence = 0.7
        #-------------------------------------------------------------
        r_twist04_const = posebone['r arm bone04'].constraints.new('COPY_ROTATION')
        r_twist04_const.target = bpy.data.objects[colprop.armatures]
        r_twist04_const.subtarget = 'r arm bone05'
        r_twist04_const.use_x = True
        r_twist04_const.use_y = False
        r_twist04_const.use_z = False
        r_twist04_const.mix_mode = 'ADD'
        r_twist04_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_twist04_const.owner_space = 'LOCAL'
        r_twist04_const.influence = 0.65
        #-------------------------------------------------------------
        r_twist03_const = posebone['r arm bone03'].constraints.new('COPY_ROTATION')
        r_twist03_const.target = bpy.data.objects[colprop.armatures]
        r_twist03_const.subtarget = 'r arm bone04'
        r_twist03_const.use_x = True
        r_twist03_const.use_y = False
        r_twist03_const.use_z = False
        r_twist03_const.mix_mode = 'ADD'
        r_twist03_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_twist03_const.owner_space = 'LOCAL'
        r_twist03_const.influence = 0.6
        #-------------------------------------------------------------
        r_twist02_const = posebone['r arm bone02'].constraints.new('COPY_ROTATION')
        r_twist02_const.target = bpy.data.objects[colprop.armatures]
        r_twist02_const.subtarget = 'r arm bone03'
        r_twist02_const.use_x = True
        r_twist02_const.use_y = False
        r_twist02_const.use_z = False
        r_twist02_const.mix_mode = 'ADD'
        r_twist02_const.target_space = 'LOCAL_OWNER_ORIENT'
        r_twist02_const.owner_space = 'LOCAL'
        r_twist02_const.influence = 0.5
        #-------------------------------------------------------------
        #Spine
        spine_const = posebone['spine'].constraints.new('COPY_ROTATION')
        spine_const.target = bpy.data.objects[colprop.armatures]
        spine_const.subtarget = 'Spine IK'
        spine_const.use_x = False
        spine_const.use_y = False
        spine_const.use_z = True
        spine_const.mix_mode = 'REPLACE'
        spine_const.influence = 0.5

        return {'FINISHED'}

class FixNames(Operator):
    bl_idname = "object.fix_names"
    bl_label = "Remove (.00x) from object names"
    bl_description = ("Self explanatory")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_collection(context) is not None

    def execute(self, context):
        colprop = bpy.context.scene.col_prop
        collection = bpy.data.collections[colprop.collections]
        armature = bpy.data.armatures

        #fix collection name
        if collection.name[-4:-2] == '.0':
            collection.name = collection.name[0:-4]
        #fix object names and remove all unused names in BlendData
        for o in collection.objects:
            if o.name[-4:-2] == '.0':
                o.name = o.name[0:-4]
            elif o.name.startswith('#XFBIN') and o.name[-5:-3] == '.0' :
                o.name = o.name[0:-5] + ']'
        for m in bpy.data.meshes:
            if m.users == 0:
                bpy.data.meshes.remove(m)
        #fix armature name
        for a in collection.objects:
            if a.type == 'ARMATURE':
                a.data.name = a.name

        #remove unused names in BlendData
        for a in armature:
            if a.name[-4:-2] == '.0' and a.users == 0:
                armature.remove(a)

        return {'FINISHED'}

class ArmatureModifier(Operator):
    bl_idname = "object.add_armature_modifier"
    bl_label = "Add armature modifier"
    bl_description = ("Add and corrects armature modifiers in meshes of a specific armature")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
        
    def execute(self, context):
        colprop = bpy.context.scene.col_prop

        for obj in bpy.data.objects[colprop.armatures].children_recursive:
            if obj.type == 'MESH':
                mod = [m for m in obj.modifiers if m.type == 'ARMATURE']
                if len(mod) == 0:
                    mod = obj.modifiers.new(bpy.data.objects[colprop.armatures].name, 'ARMATURE')
                    mod.object = bpy.data.objects[colprop.armatures]
                else:
                    mod[0].object = bpy.data.objects[colprop.armatures]

        return {'FINISHED'}


class Swap_Character_Code(Operator):
    bl_idname = "object.swap_code"
    bl_label = "Swap Character Code"
    bl_description = ("Swaps character code and model ID using the code you input")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
        
    def execute(self, context):
        settings = context.scene.col_prop
        collection = selected_collection(context)
        obj = selected_armature(context)
        clump = getattr(obj, 'xfbin_clump_data', None)
        if clump is None or len(obj.data.bones) < 2:
            self.report({'WARNING'}, "Select an XFBIN armature with a character ID bone")
            return {'CANCELLED'}

        bpy.ops.object.fix_names()
        bones = obj.data.bones
        old_id = bones[1].name
        short_code, long_code = old_id[:-4], old_id[:-2]
        new_id = settings.CharacterCode + settings.ModelID

        def rename_code(name):
            for prefix in (long_code, short_code):
                if prefix and name.startswith(prefix):
                    return settings.CharacterCode + name[len(prefix):]
            return name

        def chunk_path(path, name):
            separator = chr(92) if chr(92) in path else '/'
            parts = path.split(separator)
            if len(parts) >= 3:
                parts[-3] = settings.PathCode
            parts[-1] = name
            return separator.join(parts)

        path_parts = clump.path.replace(chr(92), '/').split('/')
        old_path_code = path_parts[-3] if len(path_parts) >= 3 else ''
        texture_object = collection.objects.get(f'#XFBIN Textures [{collection.name}]')
        for member in collection.objects:
            if member.type == 'ARMATURE' and member.name.endswith('[C]'):
                member.name = rename_code(member.name)
            elif member.name.startswith(old_id):
                member.name = new_id + member.name[len(old_id):]
            elif old_path_code and member.name.split('_')[0] == old_path_code:
                member.name = settings.PathCode + member.name[len(old_path_code):]
            if member.type == 'ARMATURE':
                member.data.name = member.name

        clump.models.clear()
        clump.model_groups.clear()
        group = clump.model_groups.add()
        group.name = 'Group'
        if isinstance(getattr(group, 'unk', None), str):
            group.unk = '7F 7F FF FF'
        for child in obj.children:
            clump.models.add().empty = child
            group.models.add().empty = child
            child.xfbin_nud_data.mesh_bone = child.name

        old_filename = path_parts[-1]
        clump.path = chunk_path(clump.path, settings.CharacterCode + old_filename[-8:])
        if settings.TexMat:
            legacy_materials = getattr(clump, 'materials', None)
            texture_data = getattr(texture_object, 'xfbin_texture_chunks_data', None)
            if texture_data:
                for texture in texture_data.texture_chunks:
                    texture.texture_name = rename_code(texture.texture_name)
                    texture.path = chunk_path(texture.path, texture.texture_name + texture.path[-4:])

            for material in legacy_materials or ():
                for texture_group in material.texture_groups:
                    for texture in texture_group.textures:
                        if texture.texture_name != 'celshade':
                            texture.texture_name = rename_code(texture.texture_name)
                            texture.path = chunk_path(texture.path, texture.texture_name + texture.path[-4:])
                material.material_name = rename_code(material.material_name)

            material_names = {}
            for mesh in obj.children_recursive:
                if mesh.type != 'MESH':
                    continue
                mesh_data = mesh.xfbin_mesh_data
                old_name = mesh_data.xfbin_material
                if old_name not in material_names:
                    new_name = rename_code(old_name)
                    material = bpy.data.materials.get(old_name) if legacy_materials is None else None
                    if material is not None and new_name != old_name:
                        material.name = new_name
                        new_name = material.name
                    metadata = getattr(material, 'xfbin_material_data', None)
                    if metadata is not None:
                        for slot in metadata.NUTextures:
                            texture = slot.texture
                            if texture is None:
                                continue
                            old_texture_name = texture.texture_name
                            new_texture_name = rename_code(old_texture_name)
                            if new_texture_name != old_texture_name:
                                texture.texture_name = new_texture_name
                                texture.path = chunk_path(texture.path, new_texture_name + texture.path[-4:])
                            if slot.texture_name != texture.texture_name:
                                slot.texture_name = texture.texture_name
                    material_names[old_name] = new_name
                if material_names[old_name] != old_name:
                    mesh_data.xfbin_material = material_names[old_name]

        collection.name = obj.name[:-4] if obj.name.endswith(' [C]') else obj.name
        settings.collections = collection.name
        settings.armatures = obj.name
        if texture_object:
            texture_object.name = f'#XFBIN Textures [{collection.name}]'
        bpy.ops.object.remove_char_code()
        bones[1].name = new_id
        bpy.ops.object.add_char_code()
        return {'FINISHED'}


class Replace_Mats(Operator):
    bl_idname = "object.replace_mats"
    bl_label = "Replace Materials ID"
    bl_description = (f'Replace material IDs for the selected meshes, if no meshes were selected, the tool will attempt to replace materials for meshes in the selected collection')
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and hasattr(bpy.types.Object, 'xfbin_mesh_data')

    def execute(self, context):
        settings = context.scene.col_prop
        active = context.active_object
        if settings.AutoMatID:
            materials = getattr(getattr(active, 'xfbin_mesh_data', None), 'materials', ())
            if not materials:
                self.report({'WARNING'}, "Select a mesh with an XFBIN material ID")
                return {'CANCELLED'}
            old_id = materials[0].material_id
        else:
            old_id = settings.Old_Material_ID.upper()

        if active and active.type == 'EMPTY':
            objects = active.children
        elif context.selected_objects:
            objects = context.selected_objects
        elif (collection := selected_collection(context)) is not None:
            objects = collection.objects
        else:
            self.report({'WARNING'}, "Select meshes or an XFBIN collection")
            return {'CANCELLED'}

        for obj in objects:
            if obj.type != 'MESH':
                continue
            for material in obj.xfbin_mesh_data.materials:
                if material.material_id == old_id:
                    material.material_id = settings.New_Material_ID
        return {'FINISHED'}


class Duplicate_XFBIN_Mat(Operator):
    bl_idname = "object.duplicate_mats"
    bl_label = "Create New XFBIN Mat"
    bl_description = (f"Creates a separate XFBIN material for the selected mesh and applies it. EXAMPLE: if a mesh has a material called body1, it will make a duplicate copy and applies it")
    
    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return context.mode == 'OBJECT' and obj is not None and obj.type == 'MESH' and hasattr(obj, 'xfbin_mesh_data')

    def execute(self, context):
        colprop = context.scene.col_prop
        active = context.active_object
        mesh_data = active.xfbin_mesh_data
        mat = mesh_data.xfbin_material
        clump = getattr(getattr(active.parent, 'parent', None), 'xfbin_clump_data', None)
        legacy_materials = getattr(clump, 'materials', None)
        if legacy_materials is None:
            original = bpy.data.materials.get(mat)
            if original is None:
                self.report({'WARNING'}, "The mesh has no XFBIN material to duplicate")
                return {'CANCELLED'}
            duplicate = original.copy()
            duplicate.name = colprop.XFBIN_Mat or f'{original.name}NEW'
            mesh_data.xfbin_material = duplicate.name
            if active.material_slots:
                active.material_slots[0].material = duplicate
            else:
                active.data.materials.append(duplicate)
            return {'FINISHED'}

        matc = legacy_materials.get(mat)
        if matc is None:
            self.report({'WARNING'}, "The mesh has no XFBIN material to duplicate")
            return {'CANCELLED'}
        new = legacy_materials.add()
        if colprop.XFBIN_Mat != '':
            new.material_name = colprop.XFBIN_Mat
        else:
            new.material_name = matc.material_name + 'NEW'


        new.field02 = matc.field02

        new.field04 = matc.field04

        new.float_format = matc.float_format

        new.floats = matc.floats

        for i in range(len(matc.texture_groups)):
            tex = new.texture_groups.add()
            for t in range(len(matc.texture_groups[i].textures)):
                    tx = tex.textures.add()
                    

        for i, tg in enumerate(new.texture_groups):
            new.texture_groups[new['texture_groups'][i].name].name = matc['texture_groups'][i]['name']
            new['texture_groups'][i]['flag'] = matc['texture_groups'][i]['flag']
            for a, t in enumerate(new['texture_groups'][i]['textures']):
                new['texture_groups'][i]['textures'][a]['name'] = matc['texture_groups'][i]['textures'][a]['name']
                new['texture_groups'][i]['textures'][a]['path'] = matc['texture_groups'][i]['textures'][a]['path']
                new['texture_groups'][i]['textures'][a]['texture'] = matc['texture_groups'][i]['textures'][a]['texture']
                new['texture_groups'][i]['textures'][a]['texture_name'] = matc['texture_groups'][i]['textures'][a]['texture_name']
        if colprop.XFBIN_Mat != '':
            bpy.context.active_object.xfbin_mesh_data.xfbin_material = colprop.XFBIN_Mat
        else:
            bpy.context.active_object.xfbin_mesh_data.xfbin_material = bpy.context.active_object.xfbin_mesh_data.xfbin_material + 'NEW'


        return {'FINISHED'}

class Copy_Bone_Pos(Operator):
    bl_idname = "object.copy_pos"
    bl_label = "Copy Bone Positions"
    bl_description = (f"Copy bone positions from target armature to the armature at the top (Main aramture)")
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'OBJECT' and selected_armature(context) is not None
                and context.scene.armaturelist is not None)

    def execute(self, context):
        armature = selected_armature(context)
        source = context.scene.armaturelist
        if source == armature or source.data == armature.data:
            self.report({'WARNING'}, "Select a different source armature")
            return {'CANCELLED'}

        bpy.ops.object.remove_char_code()
        transform = armature.matrix_world.inverted_safe() @ source.matrix_world
        matrices = {
            bone.name: transform @ bone.matrix_local
            for bone in source.data.bones if bone.name in armature.data.bones
        }
        if not matrices:
            self.report({'WARNING'}, "The armatures have no matching bone names")
            return {'CANCELLED'}

        context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            for bone in armature.data.edit_bones:
                if bone.name in matrices:
                    bone.matrix = matrices[bone.name]
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
        return {'FINISHED'}


class CreateClone(Operator):
    bl_idname = "object.clone"
    bl_label = "Create Clone"
    bl_description = (f"No description")
    
    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and selected_armature(context) is not None
    
    def execute(self, context):

        colprop = bpy.context.scene.col_prop

        armature = selected_armature(context)
        if not hasattr(armature, 'xfbin_clump_data') or len(armature.data.bones) < 2:
            self.report({'WARNING'}, "Select an XFBIN armature with a character ID bone")
            return {'CANCELLED'}
        bpy.ops.object.add_char_code()
        bpy.ops.object.select_all(action='DESELECT')
        context.view_layer.objects.active = armature

        bpy.data.objects[colprop.armatures].select_set(True)


        for o in bpy.data.objects[colprop.armatures].children_recursive:
            o.select_set(True)

        bpy.ops.object.duplicate()

        for o in bpy.context.selected_objects:
            o.name = 'xxxx' + o.name[4:]
            if o.type == 'ARMATURE':
                bpy.data.objects[o.name].data.bones[1].name = bpy.data.objects[o.name].data.bones[1].name[:-4] + colprop.CloneID
                for b in bpy.data.objects[o.name].data.bones:
                    if b != bpy.data.objects[o.name].data.bones[1]:
                        b.name = bpy.data.objects[o.name].data.bones[1].name + b.name[8:]
                o.name = bpy.data.objects[o.name].data.bones[1].name[:-4] + colprop.BodID + ' [C]'
        
        #dynamics
        if bpy.data.objects.get(f'#XFBIN Dynamics [{colprop.collections}]'):
            obj = bpy.data.objects[f'#XFBIN Dynamics [{colprop.collections}]']
            dyn_obj = bpy.data.objects.new(f'#XFBIN Dynamics [{colprop.collections[:-4]}{colprop.BodID}]', None)
            dyn_obj.empty_display_type = obj.empty_display_type
            dyn_obj.empty_display_size = obj.empty_display_size
            #link the object
            bpy.data.collections[colprop.collections].objects.link(dyn_obj)

            #copy props from old object
            bpy.context.view_layer.objects.active = obj
            bpy.ops.xfbin_panel.copy_group(prop_path='xfbin_dynamics_data', prop_name='Dynamics Properties')
            
            #paste props to the new object
            bpy.context.view_layer.objects.active = dyn_obj
            bpy.ops.xfbin_panel.paste_group(prop_path='xfbin_dynamics_data', prop_name='Dynamics Properties')
            
            #correct clump name and path
            clump_name = obj.xfbin_dynamics_data.clump_name
            path = obj.xfbin_dynamics_data.path
            dyn_obj.xfbin_dynamics_data.clump_name = obj.xfbin_dynamics_data.clump_name[:-4] + colprop.BodID
            dyn_obj.xfbin_dynamics_data.path = f'{obj.xfbin_dynamics_data.path[:-8]}{colprop.BodID}.max'

        #delete .001, .002 etc... to ensure no errors happen
        bpy.ops.object.fix_names()

        a = [o.name for o in bpy.context.selected_objects if o.name.endswith('[C]')]
       
        #make sure that armature data name = armature object name
        bpy.data.objects[a[0]].data.name = bpy.data.objects[a[0]].name
        
        for o in bpy.data.objects[a[0]].children:
            if o.name.startswith('xxxx') and o.name[:5] != 'xxxx_':
                o.name = bpy.data.objects[a[0]].data.bones[1].name + o.name[8:]

            if o.name.startswith('xxxx_'):
                for c in o.children:
                    bpy.data.objects.remove(bpy.data.objects[c.name])
                bpy.data.objects.remove(bpy.data.objects[o.name])
                
        bpy.data.objects[a[0]].xfbin_clump_data.models.clear()
        bpy.data.objects[a[0]].xfbin_clump_data.model_groups.clear()
        g = bpy.data.objects[a[0]].xfbin_clump_data.model_groups.add()
        g.name = 'Group'
        if isinstance(getattr(g, 'unk', None), str):
            g.unk = '7F 7F FF FF'
        for child in bpy.data.objects[a[0]].children:
            m = bpy.data.objects[a[0]].xfbin_clump_data.models.add()
            m.empty = child
            gm = g.models.add()
            gm.empty = child
            child.xfbin_nud_data.mesh_bone = child.name

        bpy.ops.object.select_all(action='DESELECT')


        return {'FINISHED'}

def copy_model_children(source, target, collection, rename, rename_bone):
    copies = {source: target}
    meshes = []
    for obj in source.children_recursive:
        duplicate = obj.copy()
        if obj.data is not None:
            duplicate.data = obj.data.copy()
        duplicate.name = rename(obj.name)
        collection.objects.link(duplicate)
        copies[obj] = duplicate
        if obj.type == 'MESH':
            meshes.append(duplicate)

    clump = target.xfbin_clump_data
    clump.models.clear()
    groups = clump.model_groups
    group = groups[0] if groups else groups.add()
    group.models.clear()
    for obj, duplicate in copies.items():
        if obj == source:
            continue
        duplicate.parent = copies[obj.parent]
        if duplicate.parent_type == 'BONE':
            duplicate.parent_bone = rename_bone(duplicate.parent_bone)
        for modifier in duplicate.modifiers:
            if modifier.type == 'ARMATURE' and modifier.object == source:
                modifier.object = target
        if obj.parent == source:
            nud = duplicate.xfbin_nud_data
            nud.mesh_bone = rename_bone(nud.mesh_bone)
            clump.models.add().empty = duplicate
            group.models.add().empty = duplicate
    return meshes


class Create_bod1_f(Operator):
    bl_idname = "object.bod1f"
    bl_label = "Create bod1_f model"
    bl_description = (f"Makes a mirrored model to work with Jojo ASBR")
    
    @classmethod
    def poll(cls, context):
        return (context.mode == 'OBJECT' and selected_armature(context) is not None
                and hasattr(bpy.types.Object, 'xfbin_clump_data'))

    def execute(self, context):
        settings = context.scene.col_prop
        collection = selected_collection(context)
        source = selected_armature(context)
        target_collection = bpy.data.collections.new(f'{collection.name}_f')
        context.collection.children.link(target_collection)
        target = source.copy()
        target.data = source.data.copy()
        target.name = f'{source.name}_f'
        target.data.name = target.name
        target.show_in_front = True
        target_collection.objects.link(target)
        target.xfbin_clump_data.path = source.xfbin_clump_data.path.removesuffix('.max') + '_f.max'

        code = target.data.bones[1].name if len(target.data.bones) > 2 else None
        bone_names = {bone.name: f'{bone.name}_f' for bone in target.data.bones if bone.name != code}
        for bone in target.data.bones:
            bone.name = bone_names.get(bone.name, bone.name)
        meshes = copy_model_children(
            source, target, target_collection, lambda name: f'{name}_f',
            lambda name: bone_names.get(name, name),
        )

        if settings.FlipBones:
            context.view_layer.objects.active = target
            bpy.ops.object.mode_set(mode='EDIT')
            try:
                side_markers = ('l ', 'r ', ' l', ' r', 'l_', 'r_', '_l', '_r')
                for bone in target.data.edit_bones:
                    if abs(bone.head.x) > 0.01 and not any(marker in bone.name for marker in side_markers):
                        bone.head.x *= -1
                        bone.tail.x *= -1
            finally:
                bpy.ops.object.mode_set(mode='OBJECT')

        for mesh in meshes:
            if settings.FlipMeshes:
                bpy.ops.object.select_all(action='DESELECT')
                mesh.select_set(True)
                context.view_layer.objects.active = mesh
                mesh.scale.x *= -1
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_all(action='SELECT')
                bpy.ops.mesh.flip_normals()
                bpy.ops.object.mode_set(mode='OBJECT')
                bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            group_names = {}
            for vertex_group in mesh.vertex_groups:
                name = vertex_group.name
                if settings.FlipMeshes:
                    prefix = f'{code} ' if code and name.startswith(f'{code} ') else ''
                    local_name = name[len(prefix):]
                    for left, right in (('l ', 'r '), ('r ', 'l ')):
                        if local_name.startswith(left):
                            name = prefix + right + local_name[2:]
                            break
                    else:
                        if local_name.endswith(('_l', '_r')):
                            name = name[:-1] + ('r' if name.endswith('l') else 'l')
                group_names[vertex_group] = bone_names.get(name, name)
            for vertex_group, name in group_names.items():
                if vertex_group.name != name:
                    vertex_group.name = f"__hydra_mirror_{vertex_group.index}"
            for vertex_group, name in group_names.items():
                if vertex_group.name != name:
                    vertex_group.name = name

        settings.collections = target_collection.name
        settings.armatures = target.name
        return {'FINISHED'}


def convert_body(operator, context, *, to_damage):
    source = selected_armature(context)
    if len(source.data.bones) < 2:
        operator.report({'WARNING'}, "The armature has no character ID bone")
        return {'CANCELLED'}

    old_id = source.data.bones[1].name
    character = old_id[:4]
    damage_prefix = f'{character}dmg01_'
    old_clump = source.xfbin_clump_data
    old_name = old_clump.name or source.name.removesuffix(' [C]')
    if not old_name.startswith(character) or to_damage == old_id.startswith(damage_prefix):
        operator.report({'WARNING'}, "Select a regular body" if to_damage else "Select a damage body")
        return {'CANCELLED'}

    old_prefix, new_prefix = (character, damage_prefix) if to_damage else (damage_prefix, character)
    if not old_name.startswith(old_prefix):
        operator.report({'WARNING'}, "The clump name does not match the character ID")
        return {'CANCELLED'}
    new_id = new_prefix + old_id[len(old_prefix):]
    new_name = new_prefix + old_name[len(old_prefix):]
    armature_name = f'{new_name} [C]'
    collection_name = f'{old_name}_dmg01' if to_damage else new_name
    if armature_name in bpy.data.objects or armature_name in bpy.data.armatures:
        operator.report({'WARNING'}, f'{armature_name} already exists')
        return {'CANCELLED'}

    def rename(name):
        if name == old_id or name.startswith(old_id + ' ') or name.startswith(old_id + '_'):
            return new_id + name[len(old_id):]
        return name

    def rename_path(path):
        filename = path.replace(chr(92), '/').rsplit('/', 1)[-1]
        directory = path[:-len(filename)] if filename else path
        return f'{directory}{new_name}.max'

    def model_name(name):
        return re.sub(r'\.[0-9]{3,}$', '', name)

    def damage_variant(name):
        return (not to_damage and name.startswith(old_id + ' ')
                and name.endswith(('_dmg', '_mud')))

    collection = bpy.data.collections.new(collection_name)
    context.collection.children.link(collection)
    target = source.copy()
    target.data = source.data.copy()
    target.name = armature_name
    target.data.name = armature_name
    collection.objects.link(target)

    for bone in target.data.bones:
        bone.name = rename(bone.name)

    clump = target.xfbin_clump_data
    clump.name = new_name
    clump.path = rename_path(old_clump.path)

    descendants = source.children_recursive
    omitted = set()
    for obj in source.children:
        if damage_variant(model_name(obj.name)):
            omitted.add(obj)
            omitted.update(obj.children_recursive)

    copies = {source: target}
    by_name = {}
    for obj in descendants:
        if obj in omitted:
            continue
        duplicate = obj.copy()
        if obj.data is not None:
            duplicate.data = obj.data.copy()
            duplicate.data.name = rename(model_name(obj.data.name))
        duplicate.name = rename(model_name(obj.name))
        collection.objects.link(duplicate)
        copies[obj] = duplicate
        by_name[obj.name] = duplicate
        by_name.setdefault(model_name(obj.name), duplicate)

    for obj in descendants:
        if obj in omitted:
            continue
        duplicate = copies[obj]
        duplicate.parent = copies[obj.parent]
        if duplicate.parent_type == 'BONE':
            duplicate.parent_bone = rename(duplicate.parent_bone)
        if hasattr(duplicate, 'xfbin_nud_data'):
            nud = duplicate.xfbin_nud_data
            nud.mesh_bone = rename(nud.mesh_bone)
            if hasattr(nud, 'hit_chunk_name'):
                nud.hit_chunk_name = rename(nud.hit_chunk_name)
        for modifier in duplicate.modifiers:
            if modifier.type == 'ARMATURE' and modifier.object == source:
                modifier.object = target
        for group in duplicate.vertex_groups:
            group.name = rename(group.name)

    extra_groups = getattr(clump, 'extra_groups', ())
    for models in [clump.models, *(group.models for group in clump.model_groups),
                   *(group.models for group in extra_groups)]:
        for i in reversed(range(len(models))):
            entry = models[i]
            pointer = 'object' if hasattr(entry, 'object') else 'empty'
            original = getattr(entry, pointer)
            name = model_name(original.name if original else entry.value)
            if original in omitted or damage_variant(name):
                models.remove(i)
                continue
            duplicate = copies.get(original) if original else by_name.get(entry.value)
            setattr(entry, pointer, duplicate)
            # Export groups use chunk names without Blender's uniqueness suffix.
            entry.value = rename(name)

    dynamics = getattr(target, 'xfbin_dynamics_data', None)
    if dynamics is not None:
        if dynamics.path:
            dynamics.path = rename_path(dynamics.path)
        if dynamics.clump_name == old_name:
            dynamics.clump_name = new_name
        if dynamics.name == old_name:
            dynamics.name = new_name
        for spring in dynamics.spring_groups:
            old_bone = spring.bone_spring
            new_bone = rename(old_bone)
            if old_bone != new_bone:
                initialized = spring.init_done
                spring.init_done = False
                spring.bone_spring = new_bone
                spring.name = spring.name.replace(old_bone, new_bone)
                spring.init_done = initialized
        for sphere in dynamics.collision_spheres:
            old_bone = sphere.bone_collision
            new_bone = rename(old_bone)
            if old_bone != new_bone:
                initialized = sphere.init_done
                sphere.init_done = False
                sphere.bone_collision = new_bone
                sphere.name = sphere.name.replace(old_bone, new_bone)
                sphere.init_done = initialized
            for attachment in sphere.attached_groups:
                old_bone = attachment.bone_spring
                new_bone = rename(old_bone)
                if old_bone != new_bone:
                    initialized = attachment.init_done
                    attachment.init_done = False
                    attachment.bone_spring = new_bone
                    attachment.name = attachment.name.replace(old_bone, new_bone)
                    attachment.init_done = initialized

    settings = context.scene.col_prop
    settings.collections = collection.name
    settings.armatures = target.name
    context.view_layer.objects.active = target
    return {'FINISHED'}


class ToDmgBody(Operator):
    bl_idname = "object.reg_bod"
    bl_label = "Regular to DMG"
    bl_description = "Copy the model with armor-break names and XFBIN paths"

    @classmethod
    def poll(cls, context):
        return (context.mode == 'OBJECT' and selected_armature(context) is not None
                and hasattr(bpy.types.Object, 'xfbin_clump_data'))

    def execute(self, context):
        return convert_body(self, context, to_damage=True)


class ToRegularBody(Operator):
    bl_idname = "object.dmg_bod"
    bl_label = "DMG to Regular"
    bl_description = "Copy the model with regular names and XFBIN paths"

    @classmethod
    def poll(cls, context):
        return ToDmgBody.poll(context)

    def execute(self, context):
        return convert_body(self, context, to_damage=False)


class CreateBoneList(bpy.types.Operator):
    bl_idname = "object.build_bone_list"
    bl_label = "Create Bone List"
    bl_description = "Builds the bone list from the animation and tries to automatically detect and match bones"

    def execute(self, context):
        colprop = bpy.context.scene.col_prop
        
        source = context.scene.main_armature
        target = context.scene.target_armature
        if source is None or target is None:
            self.report({'ERROR'}, "Please select both armatures")
            return {'CANCELLED'}

        # Clear the bone retargeting list
        colprop.bone_dict.clear()

        for bone in source.data.bones:
            add = colprop.bone_dict.add()
            add.bone_main = bone.name

            if bone.name in target.data.bones:
                add.bone_target = bone.name

        return {'FINISHED'}


def copy_retargeted_action(source_action, source, target, *, prune=False):
    action = source_action.copy()
    source_code, target_code = source.name[:4], target.name[:4]
    action.name = source_action.name.replace(source_code, target_code)
    animation = source.animation_data
    source_slot = getattr(animation, "action_slot", None) if animation and animation.action == source_action else None
    slot = None
    if source_slot:
        slot = next((item for item in action.slots if item.handle == source_slot.handle), None)
    if slot is None:
        object_slots = [item for item in getattr(action, "slots", ()) if item.target_id_type == 'OBJECT']
        slot = next((item for item in object_slots if item.identifier[2:] == source.name), None)
        if slot is None and object_slots:
            slot = object_slots[0]

    if slot is None:
        # Blender 4.2 actions store curves and groups directly on the action.
        channels = [action] if hasattr(action, 'fcurves') else []
    else:
        channels = [
            bag for layer in action.layers for strip in layer.strips
            if strip.type == 'KEYFRAME'
            if (bag := strip.channelbag(slot)) is not None
        ]

    for channel in channels:
        for curve in list(channel.fcurves):
            curve.data_path = curve.data_path.replace(source_code, target_code)
            if prune and curve.data_path.startswith('pose.bones['):
                try:
                    target.path_resolve(curve.data_path)
                except ValueError:
                    channel.fcurves.remove(curve)
        for group in list(channel.groups):
            group.name = group.name.replace(source_code, target_code)
            if prune and not group.channels:
                channel.groups.remove(group)

    target_animation = target.animation_data_create()
    target_animation.action = action
    if slot is not None:
        target_animation.action_slot = slot
    return action


class RetargetStormAnim(bpy.types.Operator):
    bl_idname = "object.retarget_storm_anim"
    bl_label = "Retarget Storm Anim"
    bl_description = "Retargets the animation from the source armature to the target armature"

    def execute(self, context):
        source = context.scene.main_armature
        target = context.scene.target_armature
        if source is None or target is None:
            self.report({'ERROR'}, "Please select both armatures")
            return {'CANCELLED'}

        source_action = source.animation_data.action if source.animation_data else None
        if source_action is None:
            self.report({'ERROR'}, "Source armature has no animation")
            return {'CANCELLED'}
        copy_retargeted_action(source_action, source, target)
        return {'FINISHED'}


class RetargetAllStormAnims(bpy.types.Operator):
    bl_idname = "object.retarget_all_storm_anims"
    bl_label = "Retarget All Storm Anims"
    bl_description = "Retargets all the animations from the source armature to the target armature"

    def execute(self, context):
        colprop = bpy.context.scene.col_prop
        reprop = bpy.context.scene.retarget_prop
        
        source = context.scene.main_armature
        target = context.scene.target_armature

        anims_object = bpy.data.objects.get(reprop.anims_object)

        if source is None or target is None:
            self.report({'ERROR'}, "Please select both armatures")
            return {'CANCELLED'}
        
        if not getattr(anims_object, 'xfbin_anm_chunks_data', None):
            self.report({'ERROR'}, "Select an XFBIN animation object")
            return {'CANCELLED'}

        for chunk in anims_object.xfbin_anm_chunks_data.anm_chunks:
            
            #action = bpy.data.actions.get(f'{chunk.name} ({clump.name[:-4]})')
            name = f"{chunk.name} ({source.name[:-4]})"
            #get the target action
            source_action =  bpy.data.actions.get(name)

            if source_action:
                copy_retargeted_action(source_action, source, target).use_fake_user = True
            else:
                self.report({'WARNING'}, f"Action {chunk.name} not found, skipping...")

        return {'FINISHED'}


class CloneAnmObject(bpy.types.Operator):
    bl_idname = "object.clone_anm_object"
    bl_label = "Clone Anm Object"
    bl_description = "Clones the selected anm object"

    def execute(self, context):
        colprop = bpy.context.scene.col_prop
        reprop = bpy.context.scene.retarget_prop
        
        source = context.scene.main_armature
        target = context.scene.target_armature

        source_anims_object = bpy.data.objects.get(reprop.anims_object)

        if source is None or target is None or not getattr(source_anims_object, 'xfbin_anm_chunks_data', None):
            self.report({'ERROR'}, "Select both armatures and an XFBIN animation object")
            return {'CANCELLED'}
        target_anims_object = source_anims_object.copy()
        target_anims_object.name = source_anims_object.name.replace(source.name[:4], target.name[:4])

        #get source anims object collection
        source_col = source_anims_object.users_collection[0]

        #make a new collection for the target anims object
        target_col = bpy.data.collections.new(target_anims_object.name)
        bpy.context.collection.children.link(target_col)

        #link the target anims object to the new collection
        target_col.objects.link(target_anims_object)

        #rename the anim chunks in the target anims object
        for chunk in target_anims_object.xfbin_anm_chunks_data.anm_chunks:
            
            #get the target action
            source_action =  bpy.data.actions.get(f'{chunk.name}')

            if source_action:
                target_action = copy_retargeted_action(source_action, source, target, prune=True)
                target_action.use_fake_user = True
                target_action.name = chunk.name = chunk.name.replace(source.name[:4], target.name[:4])

                #rename clumps
                for clump in chunk.anm_clumps:
                    if clump.name.startswith(source.name[:4]):

                        #rename bones
                        for bone in clump.bones:
                            if f"{source.name[:4]}" in bone.name:
                                bone.name = bone.name.replace(source.name[:4], target.name[:4])
                        
                        #rename models
                        for model in clump.models:
                            if f"{source.name[:4]}" in model.name:
                                model.name = model.name.replace(source.name[:4], target.name[:4])
                        
                        #rename clump
                        clump.name = clump.name.replace(source.name[:4], target.name[:4])
                        

        return {'FINISHED'}


class CorrectAnmNames(bpy.types.Operator):
    bl_idname = "object.correct_anm_names"
    bl_label = "Correct Anm Names"
    bl_description = "Corrects the names of the anm chunks and clumps"

    def execute(self, context):
        colprop = bpy.context.scene.col_prop
        reprop = bpy.context.scene.retarget_prop
        
        source = context.scene.main_armature
        target = context.scene.target_armature

        anims_object = bpy.data.objects.get(reprop.anims_object)

        if source is None or target is None:
            self.report({'ERROR'}, "Please select both armatures")
            return {'CANCELLED'}
        
        if not getattr(anims_object, 'xfbin_anm_chunks_data', None):
            self.report({'ERROR'}, "Select an XFBIN animation object")
            return {'CANCELLED'}

        for chunk in anims_object.xfbin_anm_chunks_data.anm_chunks:
            if not chunk.anm_clumps:
                continue
            clump = chunk.anm_clumps[0]
            action =  bpy.data.actions.get(f'{chunk.name} ({clump.name})')

            if action:
                action.name = chunk.name

        
        return {'FINISHED'}

        


class ExportDict(bpy.types.Operator, ExportHelper):
    bl_idname = "object.export_dict"
    bl_label = "Export Bones Dict"
    bl_description = "Export your bone dictionary to a json file"

    filename_ext = ".json"
    filter_glob: bpy.props.StringProperty(default='*.json;', options={'HIDDEN'})

    def execute(self, context):
        
        bone_dictionary = {}
        for i in range(len(context.scene.col_prop.bone_dict)):
            bone_dictionary[context.scene.col_prop.bone_dict[i].bone_main] = context.scene.col_prop.bone_dict[i].bone_target
        
        #save the dictionary to a json file
        with open(self.filepath, 'w') as f:
            json.dump(bone_dictionary, f, indent=4)
        
        self.report({'INFO'}, "Saved bone dictionary to " + self.filepath)
        return {'FINISHED'}

def build_texture_preview(name, textures):
    material = bpy.data.materials.new(name)
    rebuild_texture_nodes(material, textures)
    return material


def texture_image(texture):
    image_ref = texture.texture
    name = image_ref if isinstance(image_ref, str) else getattr(image_ref, 'name', texture.texture_name)
    return bpy.data.images.get(name + '_0') or bpy.data.images.get(name)


def rebuild_texture_nodes(material, textures):
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    shader = next((node for node in tree.nodes if node.type == 'BSDF_PRINCIPLED'), None)
    if shader is None:
        shader = tree.nodes.new('ShaderNodeBsdfPrincipled')
        output = next((node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL'), None)
        if output is None:
            output = tree.nodes.new('ShaderNodeOutputMaterial')
        tree.links.new(shader.outputs['BSDF'], output.inputs['Surface'])
    excluded = {'celshade', 'haching', 'haching1', 'haching2', 'haching_n', '1efc_pro_noise01'}
    color = None
    for index, texture in enumerate(textures):
        if index and texture.texture_name in excluded:
            continue
        uv = tree.nodes.new('ShaderNodeUVMap')
        uv.uv_map = f'UV_{index}'
        image = tree.nodes.new('ShaderNodeTexImage')
        image.name = f'Texture_{index}'
        image.image = texture_image(texture)
        tree.links.new(uv.outputs['UV'], image.inputs['Vector'])
        if color is None:
            clip = tree.nodes.new('ShaderNodeMath')
            clip.operation = 'GREATER_THAN'
            clip.inputs[1].default_value = 0.5
            tree.links.new(image.outputs['Alpha'], clip.inputs[0])
            tree.links.new(clip.outputs[0], shader.inputs['Alpha'])
            color = image.outputs['Color']
        else:
            mix = tree.nodes.new('ShaderNodeMixRGB')
            tree.links.new(image.outputs['Alpha'], mix.inputs[0])
            tree.links.new(color, mix.inputs[1])
            tree.links.new(image.outputs['Color'], mix.inputs[2])
            color = mix.outputs[0]
    if color is not None:
        tree.links.new(color, shader.inputs['Base Color'])


class RemakeShaders(Operator):
    bl_idname = "object.remake_shaders"
    bl_label = "Remake XFBIN Shaders"
    bl_description = "Rebuild preview materials from the imported XFBIN textures"

    @classmethod
    def poll(cls, context):
        return (context.mode == 'OBJECT' and context.object is not None
                and bool(context.object.users_collection)
                and hasattr(bpy.types.Object, 'xfbin_mesh_data'))

    def execute(self, context):
        rebuilt = {}
        for obj in context.object.users_collection[0].objects:
            if obj.type != 'MESH':
                continue
            name = obj.xfbin_mesh_data.xfbin_material
            clump = getattr(getattr(obj.parent, 'parent', None), 'xfbin_clump_data', None)
            legacy = getattr(clump, 'materials', None)
            if legacy is None:
                original = bpy.data.materials.get(name)
                metadata = getattr(original, 'xfbin_material_data', None)
                if metadata is None:
                    continue
                if name not in rebuilt:
                    textures = metadata.NUTextures
                    nodes = original.node_tree.nodes if original.node_tree else None
                    if nodes and any(node.type == 'TEX_IMAGE' for node in nodes):
                        for index, texture in enumerate(textures):
                            node = nodes.get(f'Tex{index + 1}') or nodes.get(f'Texture_{index}')
                            image = texture_image(texture)
                            if node and node.type == 'TEX_IMAGE' and image:
                                node.image = image
                    elif nodes is None or all(node.type in {'BSDF_PRINCIPLED', 'OUTPUT_MATERIAL'} for node in nodes):
                        rebuild_texture_nodes(original, textures)
                    rebuilt[name] = original
            else:
                metadata = legacy.get(name)
                if metadata is None:
                    continue
                textures = metadata.texture_groups[0].textures if metadata.texture_groups else ()

            if name not in rebuilt:
                rebuilt[name] = build_texture_preview(f'[XFBIN] {name}', textures)
            if not obj.material_slots:
                obj.data.materials.append(rebuilt[name])
            obj.material_slots[0].material = rebuilt[name]

        if not rebuilt:
            self.report({'WARNING'}, "No XFBIN mesh materials found in the active object's collection")
            return {'CANCELLED'}
        return {'FINISHED'}
