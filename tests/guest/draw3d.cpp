// SPDX-License-Identifier: GPL-3.0-or-later
// draw3d.exe 9|11|12 SECONDS: draws an orange triangle on blue over the whole screen, as fast as it can, and writes
// how many pictures a second that were and which graphics card it saw into draw3d.txt. For tests/games.py.
#include <windows.h>
#include <d3d9.h>
#include <d3d11.h>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <d3dcompiler.h>
#include <cstdio>
#include <cstdlib>

static const float BLUE[4] = { 0.1f, 0.2f, 0.8f, 1 };
static const char CORNERS[] = "float4 main(uint i : SV_VertexID) : SV_Position { float x = i == 1 ? 0.7 : i == 2 ? -0.7 : 0;"
	" float y = i == 0 ? 0.7 : -0.7; return float4(x, y, 0.5, 1); }";
static const char COLOR[] = "float4 main() : SV_Target { return float4(1, 0.5, 0, 1); }";
static HWND window;
static int width, height, frames;
static double limit;
static LARGE_INTEGER began, rate;
static char card[256] = "?";

static void say(const char *text)
{
	if (FILE *f = fopen("draw3d.txt", "w")) {
		fprintf(f, "%s\n", text);
		fclose(f);
	}
}

static void must(HRESULT result, const char *what)
{
	if (SUCCEEDED(result))
		return;
	char text[200];
	snprintf(text, sizeof(text), "FAILED %s %08lx", what, (unsigned long)result);
	say(text);
	ExitProcess(1);
}

static bool more()
{
	MSG m;
	while (PeekMessageA(&m, nullptr, 0, 0, PM_REMOVE))
		DispatchMessageA(&m);
	LARGE_INTEGER now;
	QueryPerformanceCounter(&now);
	if (!frames++)
		began = now;
	const double seconds = double(now.QuadPart - began.QuadPart) / rate.QuadPart;
	if (seconds < limit)
		return true;
	char text[400];
	snprintf(text, sizeof(text), "%.1f pictures a second on %s", (frames - 1) / seconds, card);
	say(text);
	return false;
}

static ID3DBlob *compile(const char *text, const char *target)
{
	ID3DBlob *code = nullptr, *trouble = nullptr;
	must(D3DCompile(text, strlen(text), nullptr, nullptr, nullptr, "main", target, 0, 0, &code, &trouble), target);
	return code;
}

static void remember(IDXGIAdapter *adapter)
{
	DXGI_ADAPTER_DESC d;
	if (adapter && SUCCEEDED(adapter->GetDesc(&d)))
		WideCharToMultiByte(CP_UTF8, 0, d.Description, -1, card, sizeof(card), nullptr, nullptr);
}

static void nine()
{
	IDirect3D9 *d3d = Direct3DCreate9(D3D_SDK_VERSION);
	must(d3d ? S_OK : E_FAIL, "Direct3DCreate9");
	D3DADAPTER_IDENTIFIER9 who;
	if (SUCCEEDED(d3d->GetAdapterIdentifier(0, 0, &who)))
		snprintf(card, sizeof(card), "%s", who.Description);
	D3DPRESENT_PARAMETERS p = {};
	p.Windowed = TRUE;
	p.SwapEffect = D3DSWAPEFFECT_DISCARD;
	p.BackBufferFormat = D3DFMT_X8R8G8B8;
	p.BackBufferWidth = width;
	p.BackBufferHeight = height;
	p.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
	IDirect3DDevice9 *device;
	must(d3d->CreateDevice(0, D3DDEVTYPE_HAL, window, D3DCREATE_HARDWARE_VERTEXPROCESSING, &p, &device), "device");
	const DWORD orange = 0xffff8000;
	const float w = float(width), h = float(height);
	struct { float x, y, z, rhw; DWORD color; } corners[3] = {
		{ w * 0.5f, h * 0.15f, 0.5f, 1, orange }, { w * 0.85f, h * 0.85f, 0.5f, 1, orange }, { w * 0.15f, h * 0.85f, 0.5f, 1, orange } };
	do {
		device->Clear(0, nullptr, D3DCLEAR_TARGET, D3DCOLOR_XRGB(26, 51, 204), 1, 0);
		device->BeginScene();
		device->SetRenderState(D3DRS_LIGHTING, FALSE);
		device->SetFVF(D3DFVF_XYZRHW | D3DFVF_DIFFUSE);
		device->DrawPrimitiveUP(D3DPT_TRIANGLELIST, 1, corners, sizeof(corners[0]));
		device->EndScene();
		must(device->Present(nullptr, nullptr, nullptr, nullptr), "present");
	} while (more());
}

static void eleven()
{
	DXGI_SWAP_CHAIN_DESC d = {};
	d.BufferCount = 2;
	d.BufferDesc.Width = width;
	d.BufferDesc.Height = height;
	d.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
	d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
	d.OutputWindow = window;
	d.SampleDesc.Count = 1;
	d.Windowed = TRUE;
	ID3D11Device *device;
	ID3D11DeviceContext *context;
	IDXGISwapChain *chain;
	must(D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, nullptr, 0, D3D11_SDK_VERSION, &d, &chain, &device, nullptr, &context), "device");
	IDXGIDevice *dxgi;
	IDXGIAdapter *adapter = nullptr;
	if (SUCCEEDED(device->QueryInterface(IID_PPV_ARGS(&dxgi))))
		dxgi->GetAdapter(&adapter);
	remember(adapter);
	ID3D11Texture2D *back;
	ID3D11RenderTargetView *view;
	must(chain->GetBuffer(0, IID_PPV_ARGS(&back)), "buffer");
	must(device->CreateRenderTargetView(back, nullptr, &view), "view");
	ID3DBlob *a = compile(CORNERS, "vs_5_0"), *b = compile(COLOR, "ps_5_0");
	ID3D11VertexShader *corners;
	ID3D11PixelShader *color;
	must(device->CreateVertexShader(a->GetBufferPointer(), a->GetBufferSize(), nullptr, &corners), "vertex shader");
	must(device->CreatePixelShader(b->GetBufferPointer(), b->GetBufferSize(), nullptr, &color), "pixel shader");
	const D3D11_VIEWPORT port = { 0, 0, float(width), float(height), 0, 1 };
	do {
		context->OMSetRenderTargets(1, &view, nullptr);
		context->RSSetViewports(1, &port);
		context->ClearRenderTargetView(view, BLUE);
		context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
		context->VSSetShader(corners, nullptr, 0);
		context->PSSetShader(color, nullptr, 0);
		context->Draw(3, 0);
		must(chain->Present(0, 0), "present");
	} while (more());
}

static void twelve()
{
	enum { COUNT = 2 };
	IDXGIFactory4 *factory;
	must(CreateDXGIFactory1(IID_PPV_ARGS(&factory)), "factory");
	IDXGIAdapter1 *adapter = nullptr;
	factory->EnumAdapters1(0, &adapter);
	remember(adapter);
	ID3D12Device *device;
	must(D3D12CreateDevice(adapter, D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&device)), "device");
	D3D12_COMMAND_QUEUE_DESC q = {};
	ID3D12CommandQueue *queue;
	must(device->CreateCommandQueue(&q, IID_PPV_ARGS(&queue)), "queue");
	DXGI_SWAP_CHAIN_DESC1 s = {};
	s.Width = width;
	s.Height = height;
	s.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
	s.SampleDesc.Count = 1;
	s.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
	s.BufferCount = COUNT;
	s.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
	IDXGISwapChain1 *first;
	IDXGISwapChain3 *chain;
	must(factory->CreateSwapChainForHwnd(queue, window, &s, nullptr, nullptr, &first), "swap chain");
	must(first->QueryInterface(IID_PPV_ARGS(&chain)), "swap chain 3");
	D3D12_DESCRIPTOR_HEAP_DESC hd = {};
	hd.NumDescriptors = COUNT;
	hd.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV;
	ID3D12DescriptorHeap *heap;
	must(device->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&heap)), "heap");
	const SIZE_T start = heap->GetCPUDescriptorHandleForHeapStart().ptr, step = device->GetDescriptorHandleIncrementSize(hd.Type);
	ID3D12Resource *back[COUNT];
	for (UINT i = 0; i < COUNT; i++) {
		must(chain->GetBuffer(i, IID_PPV_ARGS(&back[i])), "buffer");
		device->CreateRenderTargetView(back[i], nullptr, { start + i * step });
	}
	D3D12_ROOT_SIGNATURE_DESC rd = {};
	ID3DBlob *signature, *trouble, *a = compile(CORNERS, "vs_5_0"), *b = compile(COLOR, "ps_5_0");
	must(D3D12SerializeRootSignature(&rd, D3D_ROOT_SIGNATURE_VERSION_1, &signature, &trouble), "signature");
	ID3D12RootSignature *root;
	must(device->CreateRootSignature(0, signature->GetBufferPointer(), signature->GetBufferSize(), IID_PPV_ARGS(&root)), "root signature");
	D3D12_GRAPHICS_PIPELINE_STATE_DESC pd = {};
	pd.pRootSignature = root;
	pd.VS = { a->GetBufferPointer(), a->GetBufferSize() };
	pd.PS = { b->GetBufferPointer(), b->GetBufferSize() };
	pd.BlendState.RenderTarget[0].RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
	pd.SampleMask = UINT_MAX;
	pd.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
	pd.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
	pd.RasterizerState.DepthClipEnable = TRUE;
	pd.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
	pd.NumRenderTargets = 1;
	pd.RTVFormats[0] = s.Format;
	pd.SampleDesc.Count = 1;
	ID3D12PipelineState *pipeline;
	must(device->CreateGraphicsPipelineState(&pd, IID_PPV_ARGS(&pipeline)), "pipeline");
	ID3D12CommandAllocator *allocator;
	ID3D12GraphicsCommandList *list;
	must(device->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, IID_PPV_ARGS(&allocator)), "allocator");
	must(device->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, allocator, pipeline, IID_PPV_ARGS(&list)), "list");
	list->Close();
	ID3D12Fence *fence;
	must(device->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)), "fence");
	HANDLE done = CreateEventA(nullptr, FALSE, FALSE, nullptr);
	UINT64 turn = 0;
	const D3D12_VIEWPORT port = { 0, 0, float(width), float(height), 0, 1 };
	const D3D12_RECT all = { 0, 0, width, height };
	do {
		const UINT i = chain->GetCurrentBackBufferIndex();
		allocator->Reset();
		list->Reset(allocator, pipeline);
		D3D12_RESOURCE_BARRIER to = {};
		to.Transition = { back[i], D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES, D3D12_RESOURCE_STATE_PRESENT, D3D12_RESOURCE_STATE_RENDER_TARGET };
		list->ResourceBarrier(1, &to);
		const D3D12_CPU_DESCRIPTOR_HANDLE target = { start + i * step };
		list->OMSetRenderTargets(1, &target, FALSE, nullptr);
		list->ClearRenderTargetView(target, BLUE, 0, nullptr);
		list->SetGraphicsRootSignature(root);
		list->RSSetViewports(1, &port);
		list->RSSetScissorRects(1, &all);
		list->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
		list->DrawInstanced(3, 1, 0, 0);
		to.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET;
		to.Transition.StateAfter = D3D12_RESOURCE_STATE_PRESENT;
		list->ResourceBarrier(1, &to);
		must(list->Close(), "commands");
		ID3D12CommandList *lists[] = { list };
		queue->ExecuteCommandLists(1, lists);
		must(chain->Present(0, 0), "present");
		queue->Signal(fence, ++turn);
		if (fence->GetCompletedValue() < turn) {
			fence->SetEventOnCompletion(turn, done);
			WaitForSingleObject(done, 5000);
		}
	} while (more());
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE, LPSTR line, int)
{
	int version = 11;
	limit = 6;
	sscanf(line, "%d %lf", &version, &limit);
	WNDCLASSA c = {};
	c.lpfnWndProc = DefWindowProcA;
	c.hInstance = instance;
	c.lpszClassName = "draw3d";
	RegisterClassA(&c);
	width = GetSystemMetrics(SM_CXSCREEN);
	height = GetSystemMetrics(SM_CYSCREEN);
	char title[40];
	snprintf(title, sizeof(title), "Direct3D %d", version);
	window = CreateWindowExA(0, c.lpszClassName, title, WS_POPUP | WS_VISIBLE, 0, 0, width, height, nullptr, nullptr, instance, nullptr);
	SetForegroundWindow(window);
	QueryPerformanceFrequency(&rate);
	say("started");
	version == 9 ? nine() : version == 12 ? twelve() : eleven();
	return 0;
}
