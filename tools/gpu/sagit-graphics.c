/* Minimal offscreen Android driver check for sagit. No changes to global EGL settings. */
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <hardware/hwvulkan.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL %d %s\n", __LINE__, #x); exit(1); } } while (0)
#define LOAD(h, f) __typeof__(&f) f = dlsym(h, #f); CHECK(f)
#define VK(f) PFN_##f f = (PFN_##f)api->GetInstanceProcAddr(instance, #f); CHECK(f)

static void *library(const char *path) {
    void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!handle) {
        fprintf(stderr, "FAIL loading %s: %s\n", path, dlerror());
        exit(2);
    }
    return handle;
}

static void modules(void) {
    FILE *maps = fopen("/proc/self/maps", "r");
    if (!maps) return;
    char line[768], last[768] = {0};
    while (fgets(line, sizeof(line), maps)) {
        char *path = strchr(line, '/');
        if (!path || !(strstr(path, "adreno.so") || strstr(path, "libgsl.so")
                       || strstr(path, "libllvm-glnext.so") || strstr(path, "eglSubDriver")
                       || strstr(path, "vulkan.msm8998.so"))) continue;
        if (strcmp(last, path)) printf("Loaded %s", path);
        strcpy(last, path);
    }
    fclose(maps);
}

static void gles(const char *version) {
    void *egl = library("libEGL_adreno.so");
    void *gl = library("libGLESv2_adreno.so");
    LOAD(egl, eglGetDisplay);
    LOAD(egl, eglInitialize);
    LOAD(egl, eglGetError);
    LOAD(egl, eglChooseConfig);
    LOAD(egl, eglCreatePbufferSurface);
    LOAD(egl, eglCreateContext);
    LOAD(egl, eglMakeCurrent);
    LOAD(egl, eglDestroyContext);
    LOAD(egl, eglDestroySurface);
    LOAD(egl, eglTerminate);
    EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    CHECK(d != EGL_NO_DISPLAY);
    EGLint major, minor;
    if (!eglInitialize(d, &major, &minor)) {
        fprintf(stderr, "EGL init error %x\n", eglGetError());
        exit(3);
    }
    EGLConfig c;
    const EGLint attributes[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8,
        EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_NONE};
    const EGLint size[] = {EGL_WIDTH, 64, EGL_HEIGHT, 64, EGL_NONE};
    const EGLint attrs[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
    EGLint n = 0;
    CHECK(eglChooseConfig(d, attributes, &c, 1, &n) && n == 1);
    EGLSurface s = eglCreatePbufferSurface(d, c, size);
    CHECK(s != EGL_NO_SURFACE);
    EGLContext ctx = eglCreateContext(d, c, EGL_NO_CONTEXT, attrs);
    CHECK(ctx != EGL_NO_CONTEXT);
    CHECK(eglMakeCurrent(d, s, s, ctx));
    LOAD(gl, glGetString);
    LOAD(gl, glGetError);
    LOAD(gl, glCreateShader);
    LOAD(gl, glShaderSource);
    LOAD(gl, glCompileShader);
    LOAD(gl, glGetShaderiv);
    LOAD(gl, glAttachShader);
    LOAD(gl, glDeleteShader);
    LOAD(gl, glCreateProgram);
    LOAD(gl, glLinkProgram);
    LOAD(gl, glGetProgramiv);
    LOAD(gl, glUseProgram);
    LOAD(gl, glGetUniformLocation);
    LOAD(gl, glUniform4f);
    LOAD(gl, glDeleteProgram);
    LOAD(gl, glDrawArrays);
    LOAD(gl, glViewport);
    LOAD(gl, glReadPixels);
    const char *renderer = (const char *)glGetString(GL_RENDERER);
    const char *driver = (const char *)glGetString(GL_VERSION);
    CHECK(renderer && driver);
    printf("EGL %d.%d %s %s\n", major, minor, renderer, driver);
    CHECK(strstr(renderer, "540") && strstr(driver, version));
    const char *source[] = {
        "#version 300 es\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);"
        "gl_Position=vec4(p*2.0-1.0,0.0,1.0);}",
        "#version 300 es\nprecision highp float;uniform vec4 tint;out vec4 color;"
        "void main(){color=tint;}"};
    GLuint program = glCreateProgram();
    GLint status;
    for (int i=0; i<2; ++i) {
        GLuint shader = glCreateShader(i ? GL_FRAGMENT_SHADER : GL_VERTEX_SHADER);
        glShaderSource(shader, 1, &source[i], NULL);
        glCompileShader(shader);
        glGetShaderiv(shader, GL_COMPILE_STATUS, &status);
        CHECK(status);
        glAttachShader(program, shader);
        glDeleteShader(shader);
    }
    glLinkProgram(program);
    glGetProgramiv(program, GL_LINK_STATUS, &status);
    CHECK(status);
    glViewport(0,0,64,64);
    glUseProgram(program);
    GLint tint = glGetUniformLocation(program, "tint");
    CHECK(tint >= 0);
    GLubyte rgba[64*64][4];
    for (int frame=0; frame<32; ++frame) {
        glUniform4f(tint, frame&1, (frame>>1)&1, (frame>>2)&1, 1);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        glReadPixels(0,0,64,64,GL_RGBA,GL_UNSIGNED_BYTE,rgba);
        CHECK(glGetError()==GL_NO_ERROR);
        for (int i=0; i<64*64; ++i)
            for (int j=0; j<4; ++j)
                CHECK(rgba[i][j] == ((j==3 || ((frame>>j)&1)) ? 255 : 0));
    }
    modules();
    glDeleteProgram(program);
    CHECK(eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT));
    CHECK(eglDestroySurface(d, s));
    CHECK(eglDestroyContext(d, ctx));
    CHECK(eglTerminate(d));
    puts("PASS GLES shaders and 32 x 4096 pixels");
}

static void vulkan(const char *path) {
    void *lib = library(path);
    struct hw_module_t *m = dlsym(lib, HAL_MODULE_INFO_SYM_AS_STR);
    CHECK(m && m->methods && !strcmp(m->id, "vulkan"));
    struct hw_device_t *handle = NULL;
    CHECK(!m->methods->open(m, HWVULKAN_DEVICE_0, &handle) && handle);
    hwvulkan_device_t *api = (hwvulkan_device_t *)handle;
    VkApplicationInfo app = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName="sagit-graphics", .apiVersion=VK_API_VERSION_1_1};
    VkInstanceCreateInfo create = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
                                    .pApplicationInfo=&app};
    VkInstance instance;
    CHECK(api->CreateInstance(&create, NULL, &instance)==VK_SUCCESS);
    VK(vkEnumeratePhysicalDevices);
    VK(vkGetPhysicalDeviceProperties);
    VK(vkGetPhysicalDeviceQueueFamilyProperties);
    VK(vkCreateDevice);
    VK(vkGetDeviceProcAddr);
    VK(vkDestroyInstance);
    uint32_t count=1;
    VkPhysicalDevice gpu;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, &gpu)==VK_SUCCESS && count==1);
    VkPhysicalDeviceProperties prop;
    vkGetPhysicalDeviceProperties(gpu,&prop);
    printf("%s Vulkan %u.%u.%u driver 0x%08x\n", prop.deviceName,
           VK_VERSION_MAJOR(prop.apiVersion), VK_VERSION_MINOR(prop.apiVersion),
           VK_VERSION_PATCH(prop.apiVersion), prop.driverVersion);
    CHECK(prop.vendorID==0x5143 && strstr(prop.deviceName, "540"));
    uint32_t families=0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &families, NULL);
    CHECK(families && families<=64);
    VkQueueFamilyProperties q[64];
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &families, q);
    uint32_t index=0;
    while (index<families && !(q[index].queueFlags & VK_QUEUE_GRAPHICS_BIT)) ++index;
    CHECK(index<families);
    float priority=0.5f;
    VkDeviceQueueCreateInfo queue={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=index, .queueCount=1, .pQueuePriorities=&priority};
    VkDeviceCreateInfo info={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount=1, .pQueueCreateInfos=&queue};
    VkDevice dev;
    CHECK(vkCreateDevice(gpu, &info, NULL, &dev)==VK_SUCCESS);
#define DEV(f) PFN_##f f = (PFN_##f)vkGetDeviceProcAddr(dev, #f); CHECK(f)
    DEV(vkGetDeviceQueue);
    DEV(vkQueueWaitIdle);
    DEV(vkQueueSubmit);
    DEV(vkDestroyDevice);
    VkQueue graphics = VK_NULL_HANDLE;
    vkGetDeviceQueue(dev,index,0,&graphics);
    CHECK(graphics);
    VK(vkGetPhysicalDeviceMemoryProperties);
    DEV(vkCreateBuffer);
    DEV(vkDestroyBuffer);
    DEV(vkGetBufferMemoryRequirements);
    DEV(vkAllocateMemory);
    DEV(vkFreeMemory);
    DEV(vkBindBufferMemory);
    DEV(vkCreateCommandPool);
    DEV(vkDestroyCommandPool);
    DEV(vkAllocateCommandBuffers);
    DEV(vkBeginCommandBuffer);
    DEV(vkCmdFillBuffer);
    DEV(vkCmdPipelineBarrier);
    DEV(vkEndCommandBuffer);
    DEV(vkMapMemory);
    DEV(vkUnmapMemory);
    const uint32_t bytes=65536;
    VkBufferCreateInfo bufferInfo={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size=bytes, .usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT, .sharingMode=VK_SHARING_MODE_EXCLUSIVE};
    VkBuffer buffer;
    CHECK(vkCreateBuffer(dev,&bufferInfo,NULL,&buffer)==VK_SUCCESS);
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(dev,buffer,&requirements);
    VkPhysicalDeviceMemoryProperties mem;
    vkGetPhysicalDeviceMemoryProperties(gpu,&mem);
    VkMemoryPropertyFlags required=VK_MEMORY_PROPERTY_HOST_COHERENT_BIT |
                                     VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT;
    uint32_t type=0;
    while (type<mem.memoryTypeCount &&
           (!(requirements.memoryTypeBits & (1u<<type)) ||
           (mem.memoryTypes[type].propertyFlags & required)!=required)) ++type;
    CHECK(type<mem.memoryTypeCount && requirements.size<=1048576);
    VkMemoryAllocateInfo alloc={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize=requirements.size, .memoryTypeIndex=type};
    VkDeviceMemory memory;
    CHECK(vkAllocateMemory(dev,&alloc,NULL,&memory)==VK_SUCCESS);
    CHECK(vkBindBufferMemory(dev,buffer,memory,0)==VK_SUCCESS);
    VkCommandPoolCreateInfo poolInfo={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex=index};
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(dev,&poolInfo,NULL,&pool)==VK_SUCCESS);
    VkCommandBufferAllocateInfo cmdInfo={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=pool, .level=VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount=1};
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(dev,&cmdInfo,&cmd)==VK_SUCCESS);
    VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    CHECK(vkBeginCommandBuffer(cmd,&begin)==VK_SUCCESS);
    for (uint32_t i=0;i<16;++i)
        vkCmdFillBuffer(cmd,buffer,i*4096,4096,0x5a9a0000u+i);
    VkMemoryBarrier barrier={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,
                         0,1,&barrier,0,NULL,0,NULL);
    CHECK(vkEndCommandBuffer(cmd)==VK_SUCCESS);
    VkSubmitInfo submit={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
        .commandBufferCount=1,.pCommandBuffers=&cmd};
    CHECK(vkQueueSubmit(graphics,1,&submit,VK_NULL_HANDLE)==VK_SUCCESS);
    CHECK(vkQueueWaitIdle(graphics)==VK_SUCCESS);
    void *data=NULL;
    CHECK(vkMapMemory(dev,memory,0,bytes,0,&data)==VK_SUCCESS);
    for (uint32_t i=0; i<bytes/4; ++i)
        CHECK(((uint32_t*)data)[i]==0x5a9a0000u+i/1024);
    vkUnmapMemory(dev,memory);
    vkDestroyCommandPool(dev,pool,NULL);
    vkDestroyBuffer(dev,buffer,NULL);
    vkFreeMemory(dev,memory,NULL);
    modules();
    vkDestroyDevice(dev,NULL);
    vkDestroyInstance(instance,NULL);
    if (handle->close) handle->close(handle);
    puts("PASS Vulkan queue submission and 65536 bytes of GPU readback");
}

int main(int argc, char **argv) {
    setbuf(stdout, NULL);
    CHECK(argc == 3);
    printf("ABI %u\n", (unsigned)(8*sizeof(void *)));
    if (!strcmp(argv[1],"gl")) gles(argv[2]);
    else if (!strcmp(argv[1],"vk")) vulkan(argv[2]);
    else return 1;
    return 0;
}
