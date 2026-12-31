/* Ordinary HUKS NDK test, isolated disposable VM keys only. */
#include <huks/native_huks_api.h>
#include <huks/native_huks_param.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static int report(const char *s, struct OH_Huks_Result x) {
    printf("WINMONY_HUKS_%s_CODE=%d MSG=%.160s\n",s,x.errorCode,x.errorMsg?x.errorMsg:"none"); fflush(stdout);
    return x.errorCode;
}
static struct OH_Huks_ParamSet *make(struct OH_Huks_Param *p, unsigned n) {
    struct OH_Huks_ParamSet *s=0;
    if(report("PARAM_INIT",OH_Huks_InitParamSet(&s)) ||
       report("PARAM_ADD",OH_Huks_AddParams(s,p,n)) ||
       report("PARAM_BUILD",OH_Huks_BuildParamSet(&s))) {
       if(s) OH_Huks_FreeParamSet(&s); return 0;
    }
    return s;
}
static int mac(const struct OH_Huks_Blob *alias, struct OH_Huks_ParamSet *p, const char *msg, uint8_t *result) {
    uint8_t handleBytes[32]={0}, tokenBytes[1024]={0}, pre[64]={0};
    struct OH_Huks_Blob handle={sizeof(handleBytes),handleBytes},token={sizeof(tokenBytes),tokenBytes};
    struct OH_Huks_Blob in={strlen(msg),(uint8_t *)msg},output={32,result},intermediate={sizeof(pre),pre};
    if(report("SESSION_INIT",OH_Huks_InitSession(alias,p,&handle,&token))) return 1;
    if(report("SESSION_UPDATE",OH_Huks_UpdateSession(&handle,p,&in,&intermediate))) {
       OH_Huks_AbortSession(&handle,p);return 2;
    }
    struct OH_Huks_Blob empty={0,0};
    if(report("SESSION_FINISH",OH_Huks_FinishSession(&handle,p,&empty,&output))) {
       OH_Huks_AbortSession(&handle,p);return 3;
    }
    return output.size!=32;
}
int main(int argc, char **argv) {
    char aliasName[96];
    snprintf(aliasName,sizeof(aliasName),"winmony-isolated-probe-%ld-%ld",(long)getpid(),(long)time(0));
    struct OH_Huks_Blob alias={strlen(aliasName),(uint8_t*)aliasName};
    struct OH_Huks_Param params[5]={
      {.tag=OH_HUKS_TAG_ALGORITHM,.uint32Param=OH_HUKS_ALG_HMAC},
      {.tag=OH_HUKS_TAG_PURPOSE,.uint32Param=OH_HUKS_KEY_PURPOSE_MAC},
      {.tag=OH_HUKS_TAG_KEY_SIZE,.uint32Param=256},
      {.tag=OH_HUKS_TAG_DIGEST,.uint32Param=OH_HUKS_DIGEST_SHA256},
    };
    unsigned count=4; if(argc==2 && !strcmp(argv[1],"--de")){ params[4]=(struct OH_Huks_Param){.tag=OH_HUKS_TAG_AUTH_STORAGE_LEVEL,.uint32Param=OH_HUKS_AUTH_STORAGE_LEVEL_DE}; count=5; puts("WINMONY_TEST_NEW_DE_KEY"); } struct OH_Huks_ParamSet *p=make(params,count);
    if(!p)return 2;
    if(report("GENERATE",OH_Huks_GenerateKeyItem(&alias,p,0))) {OH_Huks_FreeParamSet(&p);return 3;}
    uint8_t a[32]={0},b[32]={0},c[32]={0},zero[32]={0};
    int tested=mac(&alias,p,"Winmony-HUKS-test-A",a)==0 && mac(&alias,p,"Winmony-HUKS-test-A",b)==0 && mac(&alias,p,"Winmony-HUKS-test-B",c)==0;
    int ok=tested && !memcmp(a,b,32) && memcmp(a,c,32) && memcmp(a,zero,32) && memcmp(c,zero,32);
    int deleted=report("DELETE",OH_Huks_DeleteKeyItem(&alias,p))==0;
    OH_Huks_FreeParamSet(&p);
    printf("WINMONY_HUKS_HMAC_TEST=%s DELETE=%d\n",ok?"PASS":"FAIL",deleted);
    return ok&&deleted?0:4;
}
