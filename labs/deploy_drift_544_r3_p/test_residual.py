import unittest
from authority import admit, sign
from cryptography.hazmat.primitives.asymmetric import ec

class Residual(unittest.TestCase):
    def setUp(self):
        self.a=ec.generate_private_key(ec.SECP256R1())
        self.ks=[ec.generate_private_key(ec.SECP256R1()) for _ in range(3)]
        self.p=dict(epoch="A",generation=2,nonce="N",held=False)
    def run_case(self, mode):
        p=self.p.copy()
        a=self.a
        ks=self.ks.copy()
        if mode=="alias": ks[1]=ks[0]
        if mode=="authority_alias": ks[0]=a
        if mode=="curve": ks[0]=ec.generate_private_key(ec.SECP384R1())
        w={str(i):k.public_key() for i,k in enumerate(ks)}
        s=sign(a,"LAB-authority",p)
        v=[(str(i),sign(k,"LAB-witness",p)) for i,k in enumerate(ks)]
        epoch,floor,nonce="A",2,"N"
        if mode=="null_payload": p=None
        if mode=="list_payload": p=[]
        if mode=="extra": p["extra"]=1
        if mode=="missing_field": del p["held"]
        if mode=="bool_generation": p["generation"]=True
        if mode=="float_generation": p["generation"]=2.0
        if mode=="empty_nonce": nonce=""
        if mode=="null_nonce": nonce=None
        if mode=="empty_epoch": epoch=""
        if mode=="bool_floor": floor=True
        if mode=="zero_floor": floor=0
        if mode=="null_votes": v=None
        if mode=="unknown_vote": v[0]=("unknown",v[0][1])
        if mode=="wrong_domain": s=sign(a,"LAB-witness",p)
        if mode=="wrong_vote_domain": v[0]=("0",sign(ks[0],"LAB-authority",p))
        if mode=="wrong_authority": a=ec.generate_private_key(ec.SECP256R1())
        if mode=="wrong_witness": w["0"]=ec.generate_private_key(ec.SECP256R1()).public_key()
        if mode=="null_key": w["0"]=None
        if mode=="null_witnesses": w=None
        if mode=="extra_vote": v.append(v[0])
        if mode=="extra_witness": w["3"]=ec.generate_private_key(ec.SECP256R1()).public_key()
        if mode=="empty_signature": s=b""
        if mode=="null_signature": s=None
        if mode=="empty_vote_signature": v[0]=("0",b"")
        if mode=="null_vote_signature": v[0]=("0",None)
        if mode=="tampered_nonce": p["nonce"]="X"
        if mode=="tampered_epoch": p["epoch"]="B"
        if mode=="tampered_hold": p["held"]=True
        if mode=="tampered_generation": p["generation"]=3
        if mode=="held_integer": p["held"]=0
        if mode=="bad_vote_shape": v[0]=("0",)
        if mode=="bad_vote_id": v[0]=([],v[0][1])
        return admit(p,s,a.public_key(),w,v,epoch,floor,nonce)
    def test_alias(self): self.assertFalse(self.run_case("alias"))
    def test_authority_alias(self): self.assertFalse(self.run_case("authority_alias"))
    def test_curve(self): self.assertFalse(self.run_case("curve"))
    def test_null_payload(self): self.assertFalse(self.run_case("null_payload"))
    def test_list_payload(self): self.assertFalse(self.run_case("list_payload"))
    def test_extra(self): self.assertFalse(self.run_case("extra"))
    def test_missing_field(self): self.assertFalse(self.run_case("missing_field"))
    def test_bool_generation(self): self.assertFalse(self.run_case("bool_generation"))
    def test_float_generation(self): self.assertFalse(self.run_case("float_generation"))
    def test_empty_nonce(self): self.assertFalse(self.run_case("empty_nonce"))
    def test_null_nonce(self): self.assertFalse(self.run_case("null_nonce"))
    def test_empty_epoch(self): self.assertFalse(self.run_case("empty_epoch"))
    def test_bool_floor(self): self.assertFalse(self.run_case("bool_floor"))
    def test_zero_floor(self): self.assertFalse(self.run_case("zero_floor"))
    def test_null_votes(self): self.assertFalse(self.run_case("null_votes"))
    def test_unknown_vote(self): self.assertFalse(self.run_case("unknown_vote"))
    def test_wrong_domain(self): self.assertFalse(self.run_case("wrong_domain"))
    def test_wrong_vote_domain(self): self.assertFalse(self.run_case("wrong_vote_domain"))
    def test_wrong_authority(self): self.assertFalse(self.run_case("wrong_authority"))
    def test_wrong_witness(self): self.assertFalse(self.run_case("wrong_witness"))
    def test_null_key(self): self.assertFalse(self.run_case("null_key"))
    def test_null_witnesses(self): self.assertFalse(self.run_case("null_witnesses"))
    def test_extra_vote(self): self.assertFalse(self.run_case("extra_vote"))
    def test_extra_witness(self): self.assertFalse(self.run_case("extra_witness"))
    def test_empty_signature(self): self.assertFalse(self.run_case("empty_signature"))
    def test_null_signature(self): self.assertFalse(self.run_case("null_signature"))
    def test_empty_vote_signature(self): self.assertFalse(self.run_case("empty_vote_signature"))
    def test_null_vote_signature(self): self.assertFalse(self.run_case("null_vote_signature"))
    def test_tampered_nonce(self): self.assertFalse(self.run_case("tampered_nonce"))
    def test_tampered_epoch(self): self.assertFalse(self.run_case("tampered_epoch"))
    def test_tampered_hold(self): self.assertFalse(self.run_case("tampered_hold"))
    def test_tampered_generation(self): self.assertFalse(self.run_case("tampered_generation"))
