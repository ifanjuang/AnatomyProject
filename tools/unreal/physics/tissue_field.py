"""Offline continuous tissue field. Illustrative profiles, not measured anatomy."""
from dataclasses import dataclass, fields
import math
from material_field import smootherstep, blend

@dataclass(frozen=True)
class Tissue:
    radial_modulus: float
    tangential_modulus: float
    bulk_modulus: float
    density: float
    damping_rate: float
    attachment_rate: float

    def __post_init__(self):
        for f in fields(self):
            v=getattr(self,f.name)
            if not math.isfinite(v) or v<0 or (f.name in ("radial_modulus","tangential_modulus","bulk_modulus","density") and v==0):
                raise ValueError("Invalid tissue property: "+f.name)

def depth(bone_distance, surface_distance):
    if any(not math.isfinite(v) or v<0 for v in (bone_distance,surface_distance)):
        raise ValueError("Invalid compartment distances")
    total=bone_distance+surface_distance
    if total<=0:
        raise ValueError("Undefined depth; rigid or explicit fallback required")
    return bone_distance/total

def layer_weights(d, fat=.28, skin=.12, transition=.11):
    if not all(map(math.isfinite,(d,fat,skin,transition))) or not (0<=d<=1 and fat>0 and skin>0 and fat+skin<1 and transition>0):
        raise ValueError("Invalid layer profile")
    # Keep both transition bands inside the domain and prevent overlap.
    width=min(transition,2*(1-fat-skin),fat,2*skin)
    a=smootherstep((d-(1-fat-skin-width/2))/width)
    b=smootherstep((d-(1-skin-width/2))/width)
    return (1-a,a*(1-b),a*b)

def mix_tissues(tissues, weights):
    return Tissue(**{f.name:blend([getattr(t,f.name) for t in tissues],weights,
        logarithmic=f.name.endswith("_modulus")) for f in fields(Tissue)})

def evaluate(d, muscle, fat_tissue, skin_tissue, **profile):
    return mix_tissues((muscle,fat_tissue,skin_tissue),layer_weights(d,**profile))

def directional_modulus(tissue, radial_cosine):
    if not math.isfinite(radial_cosine) or abs(radial_cosine)>1:
        raise ValueError("Invalid direction cosine")
    # Reduced directional approximation, not a full constitutive tensor.
    q=radial_cosine**2
    return 1/(q/tissue.radial_modulus+(1-q)/tissue.tangential_modulus)

def edge_compliance(tissue, radial_cosine, length, area):
    if not all(math.isfinite(v) and v>0 for v in (length,area)):
        raise ValueError("Invalid edge geometry")
    return length/(area*directional_modulus(tissue,radial_cosine))

def volume_compliance(tissue, rest_volume):
    if not math.isfinite(rest_volume) or rest_volume<=0:
        raise ValueError("Invalid volume")
    return rest_volume/tissue.bulk_modulus
