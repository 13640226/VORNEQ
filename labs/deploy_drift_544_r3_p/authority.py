"""Synthetic only; no TPM, network or production integration."""
import json
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidSignature

def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

def sign(key, domain, payload):
    return key.sign(canonical([domain,payload]), ec.ECDSA(hashes.SHA256()))

def verify(key, domain, payload, signature):
    try:
        key.verify(signature, canonical([domain,payload]), ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False

def _admit(payload, signature, authority, witnesses, votes, epoch, floor, nonce):
    if set(payload) != {"epoch","generation","nonce","held"}:
        return False
    if type(payload["generation"]) is not int or payload["generation"] != floor:
        return False
    if payload["epoch"] != epoch or payload["nonce"] != nonce or payload["held"] is not False:
        return False
    if not verify(authority,"LAB-authority",payload,signature):
        return False
    if len(votes) != 3 or len(witnesses) != 3 or {i for i,s in votes} != set(witnesses):
        return False
    return all(verify(witnesses[i],"LAB-witness",payload,s) for i,s in votes)

def admit(payload, signature, authority, witnesses, votes, epoch, floor, nonce):
    try:
        keys=[authority,*witnesses.values()]
        if any(not isinstance(k,ec.EllipticCurvePublicKey) or k.curve.name!="secp256r1" for k in keys):
            return False
        if len({(k.public_numbers().x,k.public_numbers().y) for k in keys})!=4:
            return False
        if not isinstance(payload,dict) or not isinstance(nonce,str) or not nonce:
            return False
        if not isinstance(epoch,str) or not epoch or type(floor) is not int or floor<1:
            return False
        return _admit(payload,signature,authority,witnesses,votes,epoch,floor,nonce)
    except (TypeError,ValueError,KeyError,AttributeError):
        return False
