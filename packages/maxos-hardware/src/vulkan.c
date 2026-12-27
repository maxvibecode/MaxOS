// SPDX-License-Identifier: GPL-3.0-or-later
/* maxos-vulkan: prints what every graphics card can do for games, as JSON.
 *
 * MaxOS doesn't keep a list of graphics cards. It asks the driver for exactly the
 * features that the translators from Direct3D to Vulkan insist on:
 *   dxvk    DXVK 3 (Direct3D 8 to 11), src/dxvk/dxvk_device_info.cpp
 *   dxvk1   DXVK 1.10.3 for older cards (Direct3D 9 to 11), src/d3d11/d3d11_device.cpp
 *   vkd3d   VKD3D-Proton 3 (Direct3D 12), libs/vkd3d/device.c
 * Each answer is true, or false together with the first thing that is missing. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <vulkan/vulkan.h>

struct card {
	VkPhysicalDeviceProperties2 properties;
	VkPhysicalDeviceVulkan12Properties p12;
	VkPhysicalDeviceVulkan13Properties p13;
	VkPhysicalDeviceTransformFeedbackPropertiesEXT stream_properties;
	VkPhysicalDevicePCIBusInfoPropertiesEXT pci;
	VkPhysicalDeviceFeatures2 features;
	VkPhysicalDeviceVulkan11Features f11;
	VkPhysicalDeviceVulkan12Features f12;
	VkPhysicalDeviceVulkan13Features f13;
	VkPhysicalDeviceDepthClipEnableFeaturesEXT clip;
	VkPhysicalDeviceRobustness2FeaturesEXT robust;
	VkPhysicalDeviceTransformFeedbackFeaturesEXT stream;
	VkPhysicalDeviceVertexAttributeDivisorFeaturesEXT divisor;
	VkPhysicalDeviceMaintenance5FeaturesKHR m5;
	VkPhysicalDeviceMaintenance6FeaturesKHR m6;
	VkPhysicalDeviceHostQueryResetFeatures reset;
	VkPhysicalDeviceShaderDrawParametersFeatures draw;
	VkExtensionProperties *extensions;
	uint32_t count;
};

static bool has(const struct card *c, const char *name)
{
	for (uint32_t i = 0; i < c->count; i++)
		if (!strcmp(c->extensions[i].extensionName, name))
			return true;
	return false;
}

static void chain(void *head, void *item)
{
	VkBaseOutStructure *last = head;
	while (last->pNext)
		last = last->pNext;
	last->pNext = item;
}

#define ADD(head, member, type) do { c->member.sType = type; chain(&c->head, &c->member); } while (0)

static void ask(VkPhysicalDevice device, struct card *c)
{
	uint32_t api;
	vkGetPhysicalDeviceProperties(device, &c->properties.properties);
	api = c->properties.properties.apiVersion;
	vkEnumerateDeviceExtensionProperties(device, NULL, &c->count, NULL);
	c->extensions = calloc(c->count + 1, sizeof *c->extensions);
	vkEnumerateDeviceExtensionProperties(device, NULL, &c->count, c->extensions);
	c->properties.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
	c->features.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
	vkGetPhysicalDeviceFeatures(device, &c->features.features);
	if (api < VK_API_VERSION_1_1)
		return;
	if (has(c, "VK_EXT_pci_bus_info"))
		ADD(properties, pci, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PCI_BUS_INFO_PROPERTIES_EXT);
	if (has(c, "VK_EXT_transform_feedback")) {
		ADD(properties, stream_properties, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_TRANSFORM_FEEDBACK_PROPERTIES_EXT);
		ADD(features, stream, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_TRANSFORM_FEEDBACK_FEATURES_EXT);
	}
	if (has(c, "VK_EXT_depth_clip_enable"))
		ADD(features, clip, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DEPTH_CLIP_ENABLE_FEATURES_EXT);
	if (has(c, "VK_EXT_robustness2") || has(c, "VK_KHR_robustness2"))
		ADD(features, robust, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ROBUSTNESS_2_FEATURES_EXT);
	if (has(c, "VK_EXT_vertex_attribute_divisor") || has(c, "VK_KHR_vertex_attribute_divisor") || api >= VK_API_VERSION_1_4)
		ADD(features, divisor, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VERTEX_ATTRIBUTE_DIVISOR_FEATURES_EXT);
	if (has(c, "VK_KHR_maintenance5") || api >= VK_API_VERSION_1_4)
		ADD(features, m5, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_5_FEATURES_KHR);
	if (has(c, "VK_KHR_maintenance6") || api >= VK_API_VERSION_1_4)
		ADD(features, m6, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_6_FEATURES_KHR);
	if (api >= VK_API_VERSION_1_2) {
		ADD(properties, p12, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_PROPERTIES);
		ADD(features, f11, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES);
		ADD(features, f12, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES);
	} else {
		ADD(features, draw, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_DRAW_PARAMETERS_FEATURES);
		if (has(c, "VK_EXT_host_query_reset"))
			ADD(features, reset, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_HOST_QUERY_RESET_FEATURES);
	}
	if (api >= VK_API_VERSION_1_3) {
		ADD(properties, p13, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_PROPERTIES);
		ADD(features, f13, VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES);
	}
	vkGetPhysicalDeviceProperties2(device, &c->properties);
	vkGetPhysicalDeviceFeatures2(device, &c->features);
}

#define NEED(group, name) do { if (!c->group.name) return #name; } while (0)
#define CORE(name) do { if (!c->features.features.name) return #name; } while (0)
#define EXTENSION(name) do { if (!has(c, name)) return name; } while (0)

static bool graphics(VkPhysicalDevice device)
{
	uint32_t count = 0;
	vkGetPhysicalDeviceQueueFamilyProperties(device, &count, NULL);
	VkQueueFamilyProperties list[count + 1];
	vkGetPhysicalDeviceQueueFamilyProperties(device, &count, list);
	for (uint32_t i = 0; i < count; i++)
		if (list[i].queueCount && (list[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) && (list[i].queueFlags & VK_QUEUE_COMPUTE_BIT))
			return true;
	return false;
}

static const char *dxvk(const struct card *c)
{
	if (c->properties.properties.apiVersion < VK_API_VERSION_1_3)
		return "Vulkan 1.3";
	CORE(depthBiasClamp); CORE(depthClamp); CORE(dualSrcBlend); CORE(fillModeNonSolid);
	CORE(fragmentStoresAndAtomics); CORE(fullDrawIndexUint32); CORE(geometryShader); CORE(imageCubeArray);
	CORE(independentBlend); CORE(multiDrawIndirect); CORE(multiViewport); CORE(occlusionQueryPrecise);
	CORE(robustBufferAccess); CORE(sampleRateShading); CORE(samplerAnisotropy); CORE(shaderClipDistance);
	CORE(shaderCullDistance); CORE(shaderImageGatherExtended); CORE(shaderInt16); CORE(shaderInt64);
	CORE(shaderSampledImageArrayDynamicIndexing); CORE(textureCompressionBC);
	NEED(f11, shaderDrawParameters); NEED(f11, storageBuffer16BitAccess);
	NEED(f12, bufferDeviceAddress); NEED(f12, descriptorIndexing); NEED(f12, storageBuffer8BitAccess);
	NEED(f12, descriptorBindingSampledImageUpdateAfterBind); NEED(f12, descriptorBindingUpdateUnusedWhilePending);
	NEED(f12, descriptorBindingPartiallyBound); NEED(f12, hostQueryReset); NEED(f12, runtimeDescriptorArray);
	NEED(f12, samplerMirrorClampToEdge); NEED(f12, scalarBlockLayout); NEED(f12, shaderInt8);
	NEED(f12, timelineSemaphore); NEED(f12, uniformBufferStandardLayout); NEED(f12, vulkanMemoryModel);
	NEED(f13, inlineUniformBlock); NEED(f13, computeFullSubgroups); NEED(f13, dynamicRendering);
	NEED(f13, maintenance4); NEED(f13, shaderDemoteToHelperInvocation); NEED(f13, shaderZeroInitializeWorkgroupMemory);
	NEED(f13, subgroupSizeControl); NEED(f13, synchronization2);
	NEED(clip, depthClipEnable); NEED(robust, robustBufferAccess2); NEED(robust, nullDescriptor);
	EXTENSION("VK_KHR_load_store_op_none"); NEED(m5, maintenance5); NEED(m6, maintenance6);
	EXTENSION("VK_KHR_swapchain");
	if (c->properties.properties.limits.maxPushConstantsSize < 256)
		return "256 bytes of push constants";
	return NULL;
}

static const char *dxvk1(const struct card *c)
{
	const bool newer = c->properties.properties.apiVersion >= VK_API_VERSION_1_2;
	if (c->properties.properties.apiVersion < VK_API_VERSION_1_1)
		return "Vulkan 1.1";
	CORE(geometryShader); CORE(robustBufferAccess); CORE(shaderStorageImageWriteWithoutFormat); CORE(depthClamp);
	CORE(depthBiasClamp); CORE(fillModeNonSolid); CORE(sampleRateShading); CORE(shaderClipDistance);
	CORE(shaderCullDistance); CORE(textureCompressionBC); CORE(occlusionQueryPrecise); CORE(independentBlend);
	CORE(multiViewport); CORE(fullDrawIndexUint32); CORE(shaderImageGatherExtended); CORE(dualSrcBlend);
	CORE(imageCubeArray); CORE(drawIndirectFirstInstance); CORE(fragmentStoresAndAtomics); CORE(multiDrawIndirect);
	CORE(tessellationShader);
	if (!(newer ? c->f11.shaderDrawParameters : c->draw.shaderDrawParameters))
		return "shaderDrawParameters";
	if (!(newer ? c->f12.hostQueryReset : c->reset.hostQueryReset))
		return "hostQueryReset";
	NEED(stream, transformFeedback); NEED(stream, geometryStreams);
	EXTENSION("VK_KHR_swapchain");
	return NULL;
}

static const char *vkd3d(const struct card *c)
{
	if (c->properties.properties.apiVersion < VK_API_VERSION_1_3)
		return "Vulkan 1.3";
	NEED(divisor, vertexAttributeInstanceRateDivisor); NEED(divisor, vertexAttributeInstanceRateZeroDivisor);
	NEED(stream_properties, transformFeedbackQueries);
	if (!c->p13.storageTexelBufferOffsetSingleTexelAlignment && c->p13.storageTexelBufferOffsetAlignmentBytes != 1)
		return "storageTexelBufferOffsetSingleTexelAlignment";
	if (!c->p13.uniformTexelBufferOffsetSingleTexelAlignment && c->p13.uniformTexelBufferOffsetAlignmentBytes != 1)
		return "uniformTexelBufferOffsetSingleTexelAlignment";
	NEED(f12, samplerMirrorClampToEdge); NEED(robust, robustBufferAccess2); NEED(robust, robustImageAccess2);
	NEED(robust, nullDescriptor); NEED(f11, shaderDrawParameters);
	if (!has(c, "VK_KHR_push_descriptor") && c->properties.properties.apiVersion < VK_API_VERSION_1_4)
		return "VK_KHR_push_descriptor";
	NEED(m5, maintenance5); NEED(m6, maintenance6);
	EXTENSION("VK_KHR_swapchain");
	return NULL;
}

static void text(const char *name, const char *value)
{
	printf("\"%s\": \"", name);
	for (; *value; value++) {
		if (*value == '"' || *value == '\\')
			putchar('\\');
		if ((unsigned char)*value >= ' ')
			putchar(*value);
	}
	printf("\"");
}

static void answer(const char *name, const char *missing)
{
	printf(", \"%s\": %s", name, missing ? "false" : "true");
	if (missing) {
		printf(", ");
		char key[32];
		snprintf(key, sizeof key, "%s_missing", name);
		text(key, missing);
	}
}

int main(void)
{
	static const char *const types[] = { "other", "integrated", "discrete", "virtual", "cpu" };
	uint32_t count = 0, version = VK_API_VERSION_1_0;
	VkInstance instance;
	VkApplicationInfo app = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "maxos-vulkan" };
	VkInstanceCreateInfo info = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app };
	/* The order of the devices must be the one games see without help */
	setenv("NODEVICE_SELECT", "1", 1);
	vkEnumerateInstanceVersion(&version);
	app.apiVersion = version;
	printf("[");
	if (vkCreateInstance(&info, NULL, &instance) != VK_SUCCESS || vkEnumeratePhysicalDevices(instance, &count, NULL) != VK_SUCCESS) {
		puts("]");
		return 0;
	}
	VkPhysicalDevice devices[count + 1];
	vkEnumeratePhysicalDevices(instance, &count, devices);
	for (uint32_t i = 0; i < count; i++) {
		struct card *c = calloc(1, sizeof *c);
		const VkPhysicalDeviceProperties *p = &c->properties.properties;
		VkPhysicalDeviceMemoryProperties memory;
		uint64_t own = 0;
		ask(devices[i], c);
		vkGetPhysicalDeviceMemoryProperties(devices[i], &memory);
		for (uint32_t n = 0; n < memory.memoryHeapCount; n++)
			if ((memory.memoryHeaps[n].flags & VK_MEMORY_HEAP_DEVICE_LOCAL_BIT) && memory.memoryHeaps[n].size > own)
				own = memory.memoryHeaps[n].size;
		const char *gap = graphics(devices[i]) ? NULL : "a graphics queue";
		printf("%s\n  {", i ? "," : "");
		text("name", p->deviceName);
		printf(", \"type\": \"%s\", \"vendor\": %u, \"device\": %u", types[p->deviceType <= 4 ? p->deviceType : 0], p->vendorID, p->deviceID);
		printf(", \"vulkan\": \"%u.%u\", \"memory\": %llu, ", VK_API_VERSION_MAJOR(p->apiVersion), VK_API_VERSION_MINOR(p->apiVersion), (unsigned long long)(own >> 20));
		text("driver", c->p12.driverName);
		printf(", ");
		text("driver_version", c->p12.driverInfo);
		if (c->pci.sType)
			printf(", \"slot\": \"%04x:%02x:%02x.%x\"", c->pci.pciDomain, c->pci.pciBus, c->pci.pciDevice, c->pci.pciFunction);
		answer("dxvk", gap ? gap : dxvk(c));
		answer("dxvk1", gap ? gap : dxvk1(c));
		answer("vkd3d", gap ? gap : vkd3d(c));
		printf("}");
	}
	puts("\n]");
	fflush(stdout);
	/* Drivers may take long to shut down; the answer is out */
	_exit(0);
}
