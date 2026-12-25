"""SAM 3.1 (Meta) en local, pour l'analyse : masques d'apres des mots anglais (« hair », « person »...). worker.
Les poids sont ceux du fichier d'origine (format Meta, aussi celui de ComfyUI) : les noms de couches sont traduits vers transformers, rien n'est telecharge.
Seul le detecteur sert : sur une video chaque image est vue seule, puis les objets sont relies par recouvrement (analyse.py)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import CH; _sys.path.pop()
import re
from pathlib import Path
TAILLE, MOTS = 1008, 32
_A = 'in_proj_'                                                        # q, k et v dans une seule matrice a l'origine
REGLES = [(r'^backbone\.vision_backbone\.trunk\.blocks\.(\d+)\.attn\.qkv\.', r'vision_encoder.backbone.layers.\1.attention.QKV.'), (r'^backbone\.vision_backbone\.trunk\.blocks\.(\d+)\.attn\.proj\.', r'vision_encoder.backbone.layers.\1.attention.o_proj.'),
          (r'^backbone\.vision_backbone\.trunk\.blocks\.(\d+)\.norm(\d)\.', r'vision_encoder.backbone.layers.\1.layer_norm\2.'), (r'^backbone\.vision_backbone\.trunk\.blocks\.', 'vision_encoder.backbone.layers.'),
          (r'^backbone\.vision_backbone\.trunk\.ln_pre\.', 'vision_encoder.backbone.layer_norm.'), (r'^backbone\.vision_backbone\.trunk\.patch_embed\.proj\.', 'vision_encoder.backbone.embeddings.patch_embeddings.projection.'),
          (r'^backbone\.vision_backbone\.trunk\.pos_embed$', 'vision_encoder.backbone.embeddings.position_embeddings'),
          (r'^backbone\.vision_backbone\.convs\.(\d)\.conv_1x1\.', r'vision_encoder.neck.fpn_layers.\1.proj1.'), (r'^backbone\.vision_backbone\.convs\.(\d)\.conv_3x3\.', r'vision_encoder.neck.fpn_layers.\1.proj2.'),
          (r'^backbone\.vision_backbone\.convs\.(\d)\.dconv_2x2_1\.', r'vision_encoder.neck.fpn_layers.\1.scale_layers.2.'), (r'^backbone\.vision_backbone\.convs\.(\d)\.dconv_2x2(_0)?\.', r'vision_encoder.neck.fpn_layers.\1.scale_layers.0.'),
          (r'^backbone\.language_backbone\.resizer\.', 'text_projection.'), (r'^backbone\.language_backbone\.encoder\.ln_final\.', 'text_encoder.text_model.final_layer_norm.'),
          (r'^backbone\.language_backbone\.encoder\.positional_embedding$', 'text_encoder.text_model.embeddings.position_embedding.weight'), (r'^backbone\.language_backbone\.encoder\.token_embedding\.', 'text_encoder.text_model.embeddings.token_embedding.'),
          (r'^backbone\.language_backbone\.encoder\.transformer\.resblocks\.', 'text_encoder.text_model.encoder.layers.'), (r'(text_encoder.*)\.attn\.', r'\1.self_attn.'), (r'(text_encoder.*)\.ln_(\d)\.', r'\1.layer_norm\2.'), (r'\.mlp\.c_fc\.', '.mlp.fc1.'), (r'\.mlp\.c_proj\.', '.mlp.fc2.'),
          (r'^dot_prod_scoring\.hs_proj\.', 'dot_product_scoring.query_proj.'), (r'^dot_prod_scoring\.prompt_proj\.', 'dot_product_scoring.text_proj.'), (r'^dot_prod_scoring\.prompt_mlp\.out_norm\.', 'dot_product_scoring.text_mlp_out_norm.'), (r'^dot_prod_scoring\.prompt_mlp\.', 'dot_product_scoring.text_mlp.'),
          (r'^geometry_encoder\.encode_norm\.', 'geometry_encoder.output_layer_norm.'), (r'^geometry_encoder\.img_pre_norm\.', 'geometry_encoder.vision_layer_norm.'), (r'^geometry_encoder\.norm\.', 'geometry_encoder.prompt_layer_norm.'), (r'^geometry_encoder\.encode\.', 'geometry_encoder.layers.'),
          (r'^transformer\.encoder\.', 'detr_encoder.'), (r'^transformer\.decoder\.norm\.', 'detr_decoder.output_layer_norm.'), (r'^transformer\.decoder\.', 'detr_decoder.'),
          (r'^(detr_decoder\.layers\.\d+)\.cross_attn\.', r'\1.vision_cross_attn.'), (r'^(detr_decoder\.layers\.\d+)\.norm1\.', r'\1.vision_cross_attn_layer_norm.'), (r'^(detr_decoder\.layers\.\d+)\.ca_text\.', r'\1.text_cross_attn.'), (r'^(detr_decoder\.layers\.\d+)\.catext_norm\.', r'\1.text_cross_attn_layer_norm.'),
          (r'^(detr_decoder\.layers\.\d+)\.norm2\.', r'\1.self_attn_layer_norm.'), (r'^(detr_decoder\.layers\.\d+)\.norm3\.', r'\1.mlp_layer_norm.'), (r'\.cross_attn_image\.', '.cross_attn.'), (r'\.linear(\d)\.', r'.mlp.fc\1.'), (r'^((?:geometry|detr)_encoder\.layers\.\d+)\.norm(\d)\.', r'\1.layer_norm\2.'),
          (r'\.bbox_embed\.', '.box_head.'), (r'\.boxRPB_embed_', '.box_rpb_embed_'), (r'\.presence_token_head\.', '.presence_head.'), (r'\.presence_token_out_norm\.', '.presence_layer_norm.'),
          (r'^segmentation_head\.cross_attend_prompt\.', 'mask_decoder.prompt_cross_attn.'), (r'^segmentation_head\.cross_attn_norm\.', 'mask_decoder.prompt_cross_attn_norm.'), (r'^segmentation_head\.instance_seg_head\.', 'mask_decoder.instance_projection.'), (r'^segmentation_head\.semantic_seg_head\.', 'mask_decoder.semantic_projection.'),
          (r'^segmentation_head\.mask_predictor\.mask_embed\.', 'mask_decoder.mask_embedder.'), (r'^segmentation_head\.', 'mask_decoder.')]


def nom(k):
    """nom d'origine (sans « detector. ») -> nom transformers"""
    for a, b in REGLES: k = re.sub(a, b, k)
    if re.search(r'^(detr_decoder\.(box_head|presence_head|ref_point_head|box_rpb_embed_[xy])|dot_product_scoring\.text_mlp)\.layers\.', k): k = re.sub(r'\.layers\.(\d)\.', lambda m: f'.layer{int(m[1]) + 1}.', k)
    return k


def traduit(D, attendus):
    """poids d'origine -> poids transformers ; q, k, v separes"""
    E = {}
    for k, v in D.items():
        n = nom(k)
        if n.endswith('position_embeddings') and v.shape[1] == 577: v = v[:, 1:]
        if '.QKV.' in n or _A in n:
            n = n.replace('.QKV.', '.{}_proj.') if '.QKV.' in n else n.replace(_A, '{}_proj.')
            for q, x in zip('qkv', v.chunk(3)): E[n.format(q)] = x.clone()
        elif n.startswith('text_encoder') and '.self_attn.o_proj.' in n: E[n.replace('.o_proj.', '.out_proj.')] = v
        elif '.out_proj.' in n and not n.startswith('text_encoder'): E[n.replace('.out_proj.', '.o_proj.')] = v
        elif n in attendus: E[n] = v
    return E


def absents(): return [f'{t} introuvable : {CH[k]}' for k, t in (('SAM3', 'poids SAM 3.1'), ('CLIP_VOCAB', 'vocabulaire CLIP')) if not Path(CH[k]).exists()]


def charge():
    import torch
    from safetensors.torch import load_file
    from transformers import CLIPTokenizer, Sam3Config, Sam3Model
    with torch.device('meta'): m = Sam3Model(Sam3Config())
    D = {k[9:]: v for k, v in load_file(CH['SAM3']).items() if k.startswith('detector.')}; E = traduit(D, set(m.state_dict())); m = m.to_empty(device='cuda')
    m.vision_encoder.neck.fpn_layers[3].to(dtype=torch.float32)
    manque, trop = m.load_state_dict({k: v.float() for k, v in E.items()}, strict=False)
    libres = [k for k in manque if not k.startswith(('vision_encoder.neck.fpn_layers.3.', 'text_encoder.text_projection.'))]      # dernier etage et texte global : calcules mais jamais lus ici
    if libres or trop: raise ValueError(f'poids SAM 3.1 inattendus : {libres[:3]} {trop[:3]}')
    for p in m.vision_encoder.neck.fpn_layers[3].parameters(): p.data.zero_()
    m.text_encoder.text_projection.weight.data.zero_()
    neuf = Sam3Model(Sam3Config()) if any(b.numel() for b in m.buffers()) else None      # tables calculees (positions) : absentes du fichier
    if neuf is not None:
        for (n, b), (_, c) in zip(m.named_buffers(), neuf.named_buffers()): b.data.copy_(c.data.to(b.device))
    return m.eval(), CLIPTokenizer(str(Path(CH['CLIP_VOCAB']) / 'vocab.json'), str(Path(CH['CLIP_VOCAB']) / 'merges.txt'))


def masques(M, im, mots, seuil=.5):
    """image PIL, liste de mots -> [{mot, score, boite [x0, y0, x1, y1], masque (h, w) bool}], le plus sur d'abord"""
    import numpy as np, torch, torch.nn.functional as F
    m, tk = M; W, H = im.size; x = torch.from_numpy(np.asarray(im.convert('RGB').resize((TAILLE, TAILLE), 2), np.float32).copy()).permute(2, 0, 1)[None].cuda() / 127.5 - 1; L = []
    with torch.inference_mode(), torch.autocast('cuda', torch.bfloat16):
        v = m.get_vision_features(pixel_values=x)
        for mot in mots:
            i = tk(mot, truncation=True, max_length=MOTS)['input_ids']; a = torch.tensor([[1] * len(i) + [0] * (MOTS - len(i))], device='cuda'); i = torch.tensor([i + [0] * (MOTS - len(i))], device='cuda')
            o = m(vision_embeds=v, input_ids=i, attention_mask=a); s = o.pred_logits[0].float().sigmoid() * o.presence_logits[0].float().sigmoid(); k = (s > seuil).nonzero()[:, 0]; k = k[s[k].argsort(descending=True)]
            for j in k.tolist():
                q = F.interpolate(o.pred_masks[0, j][None, None].float(), (H, W), mode='bilinear', align_corners=False)[0, 0] > 0; b = (o.pred_boxes[0, j].float().cpu().numpy() * [W, H, W, H]).round(1).tolist()
                L.append({'mot': mot, 'score': round(float(s[j]), 3), 'boite': b, 'masque': q.cpu().numpy()})
    return L
