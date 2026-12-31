/* The original firmware has no exported pthread_setcanceltype implementation.
 * Do not claim success or emulate asynchronous cancellation. The offscreen
 * Vulkan experiment may proceed only if this unsupported WSI path is not used. */
#include <stdio.h>
#include <stdlib.h>
__attribute__((visibility("default"))) int pthread_setcanceltype(int type,int *oldtype){
 (void)oldtype;fprintf(stderr,"WINMONY_MESA_UNSUPPORTED_CANCELTYPE type=%d\n",type);fflush(stderr);abort();
}
