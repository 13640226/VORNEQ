/* Synthetic feasibility probe, not a PostgreSQL extension. */
#include <openssl/evp.h>
#include <openssl/ec.h>
#include <openssl/core_names.h>
#include <stdio.h>
#include <string.h>
static int verify(EVP_PKEY *k,const unsigned char *m,size_t n,const unsigned char *s,size_t z) {
    char group[80]; size_t len=0;
    if (!EVP_PKEY_is_a(k,"EC") || !EVP_PKEY_get_utf8_string_param(k,OSSL_PKEY_PARAM_GROUP_NAME,group,sizeof group,&len) || strcmp(group,"prime256v1")) return 0;
    EVP_MD_CTX *c=EVP_MD_CTX_new();
    if (!c) return 0;
    int ok=EVP_DigestVerifyInit(c,NULL,EVP_sha256(),NULL,k)==1 && EVP_DigestVerify(c,s,z,m,n)==1;
    EVP_MD_CTX_free(c); return ok;
}
int main(void) {
    EVP_PKEY *k=EVP_PKEY_Q_keygen(NULL,NULL,"EC","prime256v1"), *other=EVP_PKEY_Q_keygen(NULL,NULL,"EC","prime256v1"), *wrong=EVP_PKEY_Q_keygen(NULL,NULL,"EC","secp384r1");
    EVP_MD_CTX *c=EVP_MD_CTX_new();
    unsigned char sig[256]; size_t z=sizeof sig;
    const unsigned char m[]="LAB-authority:epoch-A:generation-2:nonce-N";
    if (!k || !other || !wrong || !c || EVP_DigestSignInit(c,NULL,EVP_sha256(),NULL,k)!=1 || EVP_DigestSign(c,sig,&z,m,sizeof m-1)!=1) return 1;
    if (!verify(k,m,sizeof m-1,sig,z) || verify(other,m,sizeof m-1,sig,z) || verify(wrong,m,sizeof m-1,sig,z) || verify(k,m,sizeof m-2,sig,z) || verify(k,m,sizeof m-1,sig,1)) return 2;
    puts("P256 valid, wrong key, wrong curve, changed message, truncated signature: 5/5");
    EVP_MD_CTX_free(c); EVP_PKEY_free(k); EVP_PKEY_free(other); EVP_PKEY_free(wrong); return 0;
}
