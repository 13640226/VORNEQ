#include "postgres.h"
#include "fmgr.h"
#include "varatt.h"
#include "utils/builtins.h"
#include <openssl/evp.h>
#include <openssl/x509.h>
#include <openssl/core_names.h>
PG_MODULE_MAGIC;
PG_FUNCTION_INFO_V1(lab_p256_verify);
Datum lab_p256_verify(PG_FUNCTION_ARGS) {
    bytea *pub=PG_GETARG_BYTEA_PP(0), *msg=PG_GETARG_BYTEA_PP(1), *sig=PG_GETARG_BYTEA_PP(2);
    size_t pn=VARSIZE_ANY_EXHDR(pub), mn=VARSIZE_ANY_EXHDR(msg), sn=VARSIZE_ANY_EXHDR(sig);
    if (!pn || pn>512 || mn>65536 || !sn || sn>80) PG_RETURN_BOOL(false);
    const unsigned char *p=(const unsigned char *)VARDATA_ANY(pub), *end=p+pn;
    EVP_PKEY *key=d2i_PUBKEY(NULL,&p,pn);
    EVP_MD_CTX *ctx=NULL;
    char group[80]; size_t len=0;
    bool ok=false;
    if (key && p==end && EVP_PKEY_is_a(key,"EC") &&
        EVP_PKEY_get_utf8_string_param(key,OSSL_PKEY_PARAM_GROUP_NAME,group,sizeof group,&len) &&
        strcmp(group,"prime256v1")==0) {
        ctx=EVP_MD_CTX_new();
        ok=ctx && EVP_DigestVerifyInit(ctx,NULL,EVP_sha256(),NULL,key)==1 &&
            EVP_DigestVerify(ctx,(unsigned char *)VARDATA_ANY(sig),sn,(unsigned char *)VARDATA_ANY(msg),mn)==1;
    }
    EVP_MD_CTX_free(ctx); EVP_PKEY_free(key);
    PG_RETURN_BOOL(ok);
}
