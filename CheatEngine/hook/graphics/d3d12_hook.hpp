#include <windows.h>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <stdio.h>
#include <math.h>
#include "../core/shared_state.hpp"
#include "../engine/lua_engine.hpp"
#include "../input/input_hook.hpp"

// Link libraries: -ld3d12 -ldxgi 

namespace D3D12Hook {
    typedef HRESULT(__stdcall* PresentPtr)(IDXGISwapChain3* pSwapChain, UINT SyncInterval, UINT Flags);
    typedef void(__stdcall* ExecuteCommandListsPtr)(ID3D12CommandQueue* pQueue, UINT NumCommandLists, ID3D12CommandList* const* ppCommandLists);

    inline PresentPtr oPresent = nullptr;
    inline ExecuteCommandListsPtr oExecuteCommandLists = nullptr;
    using DirectX::Log;
    using DirectX::Vertex;
    using DirectX::AddCircle;
    using DirectX::AddFilledCircle;
    using DirectX::AddChar;
    using DirectX::HookVTable;
    using DirectX::BuildUIMesh;
    void InitFont(ID3D12Device* device, ID3D12CommandQueue* commandQueue);

    inline bool g_bInitialized = false;
    inline bool show_crosshair = true; 
    inline bool wallhack = false;
    
    // D3D12 Rendering Resources
    inline ID3D12Device* g_pd3dDevice = nullptr;
    inline ID3D12CommandQueue* g_pCommandQueue = nullptr;
    inline ID3D12DescriptorHeap* g_pd3dRtvDescHeap = nullptr;
    inline ID3D12DescriptorHeap* g_pd3dSrvDescHeap = nullptr;
    inline ID3D12PipelineState* g_pd3dPipelineState = nullptr;
    inline ID3D12PipelineState* g_pd3dPipelineStateFill = nullptr;
    inline ID3D12RootSignature* g_pd3dRootSignature = nullptr;
    inline ID3D12GraphicsCommandList* g_pd3dCommandList = nullptr;
    inline ID3D12CommandAllocator* g_pCommandAllocators[4] = { nullptr }; // BufferCount = 4 max
    inline ID3D12Resource* g_pVertexBuffer = nullptr;
    inline ID3D12Resource* g_pFontTexture = nullptr;
    inline D3D12_VERTEX_BUFFER_VIEW g_VertexBufferView;




    // --- Hooks ---

    inline void __stdcall hkExecuteCommandLists(ID3D12CommandQueue* pQueue, UINT NumCommandLists, ID3D12CommandList* const* ppCommandLists) {
        if (!g_pCommandQueue && pQueue->GetDesc().Type == D3D12_COMMAND_LIST_TYPE_DIRECT) {
            g_pCommandQueue = pQueue;
            printf("[Pyngine] D3D12 Queue Captured: %p\n", g_pCommandQueue);
        }
        oExecuteCommandLists(pQueue, NumCommandLists, ppCommandLists);
    }

    // --- D3D12 Rendering Logic ---
    using DirectX::shaderCode;





    inline void InitFont(ID3D12Device* device, ID3D12CommandQueue* commandQueue) {
        if (g_pFontTexture) return;

        const int texSide = 512;
        std::vector<uint8_t> pixels(texSide * texSide, 0);
        DirectX::CreateFontAtlas(pixels, texSide, texSide);

        D3D12_HEAP_PROPERTIES defaultHeapProps = { D3D12_HEAP_TYPE_DEFAULT, D3D12_CPU_PAGE_PROPERTY_UNKNOWN, D3D12_MEMORY_POOL_UNKNOWN, 1, 1 };
        D3D12_RESOURCE_DESC resDesc = { D3D12_RESOURCE_DIMENSION_TEXTURE2D, 0, (UINT64)texSide, (UINT)texSide, 1, 1, DXGI_FORMAT_R8_UNORM, { 1, 0 }, D3D12_TEXTURE_LAYOUT_UNKNOWN, D3D12_RESOURCE_FLAG_NONE };
        
        if (FAILED(device->CreateCommittedResource(&defaultHeapProps, D3D12_HEAP_FLAG_NONE, &resDesc, D3D12_RESOURCE_STATE_COPY_DEST, nullptr, __uuidof(ID3D12Resource), (void**)&g_pFontTexture))) {
            Log("[Pyngine] Failed to create font texture resource (DEFAULT).\n");
            return;
        }

        ID3D12Resource* uploadBuffer = nullptr;
        D3D12_HEAP_PROPERTIES uploadHeapProps = { D3D12_HEAP_TYPE_UPLOAD, D3D12_CPU_PAGE_PROPERTY_UNKNOWN, D3D12_MEMORY_POOL_UNKNOWN, 1, 1 };
        D3D12_RESOURCE_DESC bufDesc = { D3D12_RESOURCE_DIMENSION_BUFFER, 0, (UINT64)(texSide * texSide), 1, 1, 1, DXGI_FORMAT_UNKNOWN, { 1, 0 }, D3D12_TEXTURE_LAYOUT_ROW_MAJOR, D3D12_RESOURCE_FLAG_NONE };

        if (FAILED(device->CreateCommittedResource(&uploadHeapProps, D3D12_HEAP_FLAG_NONE, &bufDesc, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr, __uuidof(ID3D12Resource), (void**)&uploadBuffer))) {
             Log("[Pyngine] Failed to create upload buffer.\n");
             g_pFontTexture->Release(); g_pFontTexture = nullptr;
             return;
        }

        D3D12_RANGE readRange = { 0, 0 };
        void* pData = nullptr;
        if (SUCCEEDED(uploadBuffer->Map(0, &readRange, &pData))) {
            memcpy(pData, pixels.data(), pixels.size());
            uploadBuffer->Unmap(0, nullptr);
        }

        ID3D12CommandAllocator* cmdAlloc = nullptr;
        ID3D12GraphicsCommandList* cmdList = nullptr;
        device->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, __uuidof(ID3D12CommandAllocator), (void**)&cmdAlloc);
        device->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, cmdAlloc, nullptr, __uuidof(ID3D12GraphicsCommandList), (void**)&cmdList);

        D3D12_TEXTURE_COPY_LOCATION srcLoc = {};
        srcLoc.pResource = uploadBuffer;
        srcLoc.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        srcLoc.PlacedFootprint.Offset = 0;
        srcLoc.PlacedFootprint.Footprint.Format = DXGI_FORMAT_R8_UNORM;
        srcLoc.PlacedFootprint.Footprint.Width = texSide;
        srcLoc.PlacedFootprint.Footprint.Height = texSide;
        srcLoc.PlacedFootprint.Footprint.Depth = 1;
        srcLoc.PlacedFootprint.Footprint.RowPitch = texSide; 
        
        D3D12_TEXTURE_COPY_LOCATION dstLoc = {};
        dstLoc.pResource = g_pFontTexture;
        dstLoc.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        dstLoc.SubresourceIndex = 0;

        cmdList->CopyTextureRegion(&dstLoc, 0, 0, 0, &srcLoc, nullptr);

        D3D12_RESOURCE_BARRIER barrier = {};
        barrier.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        barrier.Transition.pResource = g_pFontTexture;
        barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_COPY_DEST;
        barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE;
        barrier.Transition.Subresource = 0xffffffff;
        cmdList->ResourceBarrier(1, &barrier);

        cmdList->Close();
        
        ID3D12CommandList* ppCommandLists[] = { cmdList };
        commandQueue->ExecuteCommandLists(1, ppCommandLists);

        ID3D12Fence* fence = nullptr;
        device->CreateFence(0, D3D12_FENCE_FLAG_NONE, __uuidof(ID3D12Fence), (void**)&fence);
        HANDLE fenceEvent = CreateEvent(nullptr, FALSE, FALSE, nullptr);
        
        commandQueue->Signal(fence, 1);
        if (fence->GetCompletedValue() < 1) {
            fence->SetEventOnCompletion(1, fenceEvent);
            WaitForSingleObject(fenceEvent, INFINITE);
        }

        CloseHandle(fenceEvent);
        fence->Release();
        cmdList->Release();
        cmdAlloc->Release();
        uploadBuffer->Release();

        D3D12_DESCRIPTOR_HEAP_DESC srvHeapDesc = {};
        srvHeapDesc.NumDescriptors = 1;
        srvHeapDesc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;
        srvHeapDesc.Flags = D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
        if (FAILED(device->CreateDescriptorHeap(&srvHeapDesc, __uuidof(ID3D12DescriptorHeap), (void**)&g_pd3dSrvDescHeap))) {
             Log("[Pyngine] Failed to create SRV heap.\n");
             return;
        }

        D3D12_SHADER_RESOURCE_VIEW_DESC srvDesc = {};
        srvDesc.Format = DXGI_FORMAT_R8_UNORM;
        srvDesc.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
        srvDesc.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srvDesc.Texture2D.MipLevels = 1;
        device->CreateShaderResourceView(g_pFontTexture, &srvDesc, g_pd3dSrvDescHeap->GetCPUDescriptorHandleForHeapStart());

        printf("[Pyngine] D3D12 Font Atlas Initialized.\n");
    }

    inline void InitResources(IDXGISwapChain3* pSwapChain) {
        if (g_pd3dPipelineState) return;
        
        InitFont(g_pd3dDevice, g_pCommandQueue);
        ID3DBlob* vsBlob = nullptr;
        ID3DBlob* psBlob = nullptr;
        ID3DBlob* errorBlob = nullptr;
        
        D3DCompile(shaderCode, strlen(shaderCode), nullptr, nullptr, nullptr, "VS_Main", "vs_5_0", 0, 0, &vsBlob, &errorBlob);
        if (errorBlob) {
             Log("[Pyngine] VS Compile Error: %s\n", (char*)errorBlob->GetBufferPointer());
             errorBlob->Release();
             errorBlob = nullptr;
        }
        if (!vsBlob) return;

        D3DCompile(shaderCode, strlen(shaderCode), nullptr, nullptr, nullptr, "PS_Main", "ps_5_0", 0, 0, &psBlob, &errorBlob);
        if (errorBlob) {
             Log("[Pyngine] PS Compile Error: %s\n", (char*)errorBlob->GetBufferPointer());
             errorBlob->Release();
             errorBlob = nullptr;
        }
        if (!psBlob) return;
        
        D3D12_DESCRIPTOR_RANGE range = {};
        range.RangeType = D3D12_DESCRIPTOR_RANGE_TYPE_SRV;
        range.NumDescriptors = 1;
        range.BaseShaderRegister = 0;
        range.RegisterSpace = 0;
        range.OffsetInDescriptorsFromTableStart = D3D12_DESCRIPTOR_RANGE_OFFSET_APPEND;

        D3D12_ROOT_PARAMETER param = {};
        param.ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
        param.DescriptorTable.NumDescriptorRanges = 1;
        param.DescriptorTable.pDescriptorRanges = &range;
        param.ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;

        D3D12_STATIC_SAMPLER_DESC sampler = {};
        sampler.Filter = D3D12_FILTER_MIN_MAG_MIP_LINEAR;
        sampler.AddressU = D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
        sampler.AddressV = D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
        sampler.AddressW = D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
        sampler.ComparisonFunc = D3D12_COMPARISON_FUNC_NEVER;
        sampler.MaxLOD = D3D12_FLOAT32_MAX;
        sampler.ShaderRegister = 0;
        sampler.RegisterSpace = 0;
        sampler.ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;

        D3D12_ROOT_SIGNATURE_DESC rootSignatureDesc = {};
        rootSignatureDesc.NumParameters = 1;
        rootSignatureDesc.pParameters = &param;
        rootSignatureDesc.NumStaticSamplers = 1;
        rootSignatureDesc.pStaticSamplers = &sampler;
        rootSignatureDesc.Flags = D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT;

        ID3DBlob* signature = nullptr;
        D3D12SerializeRootSignature(&rootSignatureDesc, D3D_ROOT_SIGNATURE_VERSION_1, &signature, nullptr);
        if (FAILED(g_pd3dDevice->CreateRootSignature(0, signature->GetBufferPointer(), signature->GetBufferSize(), __uuidof(ID3D12RootSignature), (void**)&g_pd3dRootSignature))) {
            Log("[Pyngine] Failed to create Root Signature.\n");
            return;
        }
        signature->Release();

        D3D12_GRAPHICS_PIPELINE_STATE_DESC psoDesc = {};
        D3D12_INPUT_ELEMENT_DESC inputElementDescs[] = {
            { "POSITION", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 0, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0 },
            { "TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 16, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0 },
            { "COLOR", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 24, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0 }
        };
        psoDesc.InputLayout = { inputElementDescs, _countof(inputElementDescs) };
        psoDesc.pRootSignature = g_pd3dRootSignature;
        psoDesc.VS = { vsBlob->GetBufferPointer(), vsBlob->GetBufferSize() };
        psoDesc.PS = { psBlob->GetBufferPointer(), psBlob->GetBufferSize() };
        psoDesc.RasterizerState = { D3D12_FILL_MODE_SOLID, D3D12_CULL_MODE_NONE, FALSE, D3D12_DEFAULT_DEPTH_BIAS, D3D12_DEFAULT_DEPTH_BIAS_CLAMP, D3D12_DEFAULT_SLOPE_SCALED_DEPTH_BIAS, TRUE, FALSE, FALSE, 0, D3D12_CONSERVATIVE_RASTERIZATION_MODE_OFF };
        psoDesc.BlendState = { FALSE, FALSE, { { TRUE, FALSE, D3D12_BLEND_SRC_ALPHA, D3D12_BLEND_INV_SRC_ALPHA, D3D12_BLEND_OP_ADD, D3D12_BLEND_ONE, D3D12_BLEND_ZERO, D3D12_BLEND_OP_ADD, D3D12_LOGIC_OP_NOOP, D3D12_COLOR_WRITE_ENABLE_ALL } } };
        psoDesc.DepthStencilState.DepthEnable = FALSE;
        psoDesc.DepthStencilState.StencilEnable = FALSE;
        psoDesc.SampleMask = UINT_MAX;
        psoDesc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_LINE;
        psoDesc.NumRenderTargets = 1;
        psoDesc.RTVFormats[0] = DXGI_FORMAT_R8G8B8A8_UNORM; 
        psoDesc.SampleDesc.Count = 1;
        
        if (FAILED(g_pd3dDevice->CreateGraphicsPipelineState(&psoDesc, __uuidof(ID3D12PipelineState), (void**)&g_pd3dPipelineState))) {
             Log("[Pyngine] Failed to create PSO.\n");
             return;
        }

        psoDesc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
        g_pd3dDevice->CreateGraphicsPipelineState(&psoDesc, __uuidof(ID3D12PipelineState), (void**)&g_pd3dPipelineStateFill);
        
        for(int i=0; i<4; ++i) g_pd3dDevice->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, __uuidof(ID3D12CommandAllocator), (void**)&g_pCommandAllocators[i]);
        g_pd3dDevice->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, g_pCommandAllocators[0], g_pd3dPipelineState, __uuidof(ID3D12GraphicsCommandList), (void**)&g_pd3dCommandList);
        g_pd3dCommandList->Close();
        
        D3D12_HEAP_PROPERTIES heapProps = { D3D12_HEAP_TYPE_UPLOAD, D3D12_CPU_PAGE_PROPERTY_UNKNOWN, D3D12_MEMORY_POOL_UNKNOWN, 1, 1 };
        D3D12_RESOURCE_DESC resDesc = { D3D12_RESOURCE_DIMENSION_BUFFER, 0, 4096 * sizeof(Vertex), 1, 1, 1, DXGI_FORMAT_UNKNOWN, { 1, 0 }, D3D12_TEXTURE_LAYOUT_ROW_MAJOR, D3D12_RESOURCE_FLAG_NONE };
        if (FAILED(g_pd3dDevice->CreateCommittedResource(&heapProps, D3D12_HEAP_FLAG_NONE, &resDesc, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr, __uuidof(ID3D12Resource), (void**)&g_pVertexBuffer))) {
            Log("[Pyngine] Failed to create Vertex Buffer.\n");
            return;
        }
        
        g_VertexBufferView.BufferLocation = g_pVertexBuffer->GetGPUVirtualAddress();
        g_VertexBufferView.StrideInBytes = sizeof(Vertex);
        g_VertexBufferView.SizeInBytes = 4096 * sizeof(Vertex);
        
        printf("[Pyngine] D3D12 Resources Initialized.\n");
    }

    inline void EnsureInitialized(IDXGISwapChain3* pSwapChain) {
        if (!g_bInitialized && g_pCommandQueue) {
            Log("[D3D12] Attempting GetDevice(D3D12)...");
            if (SUCCEEDED(pSwapChain->GetDevice(__uuidof(ID3D12Device), (void**)&g_pd3dDevice))) {
                Log("[D3D12] Got Device! Initializing...");
                D3D12_DESCRIPTOR_HEAP_DESC desc = { D3D12_DESCRIPTOR_HEAP_TYPE_RTV, 8, D3D12_DESCRIPTOR_HEAP_FLAG_NONE, 1 };
                if (SUCCEEDED(g_pd3dDevice->CreateDescriptorHeap(&desc, __uuidof(ID3D12DescriptorHeap), (void**)&g_pd3dRtvDescHeap))) {
                    InitResources(pSwapChain);
                    g_bInitialized = true;
                    
                    // Hook Input
                    DXGI_SWAP_CHAIN_DESC desc;
                    pSwapChain->GetDesc(&desc);
                    InputHook::Initialize(desc.OutputWindow);
                }
            } else {
                 Log("[D3D12] GetDevice(D3D12) Failed (Expected for D3D11 games)");
            }
        }
    }

    inline void RenderOverlay(IDXGISwapChain3* pSwapChain, bool log_frame) {
        if (!g_bInitialized || !g_pCommandQueue) return;

        if (log_frame) Log("[D3D12] Render Start");
        SharedState::ClearLuaElements();

        LuaEngine::OnFrame();
        
        static int frame_log = 0;
        if (++frame_log >= 600) {
            frame_log = 0;
        }
        
        UINT bbIdx = pSwapChain->GetCurrentBackBufferIndex();
        ID3D12Resource* pBackBuffer = nullptr;
        pSwapChain->GetBuffer(bbIdx, __uuidof(ID3D12Resource), (void**)&pBackBuffer);
        
        D3D12_CPU_DESCRIPTOR_HANDLE rtvHandle = g_pd3dRtvDescHeap->GetCPUDescriptorHandleForHeapStart();
        rtvHandle.ptr += bbIdx * g_pd3dDevice->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_RTV);
        
        g_pd3dDevice->CreateRenderTargetView(pBackBuffer, nullptr, rtvHandle);
        
        ID3D12CommandAllocator* pAlloc = g_pCommandAllocators[bbIdx];
        pAlloc->Reset();
        g_pd3dCommandList->Reset(pAlloc, g_pd3dPipelineState);
        
        // Transition backbuffer to RTV state
        D3D12_RESOURCE_BARRIER barrier = { D3D12_RESOURCE_BARRIER_TYPE_TRANSITION, D3D12_RESOURCE_BARRIER_FLAG_NONE, { pBackBuffer, D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES, D3D12_RESOURCE_STATE_PRESENT, D3D12_RESOURCE_STATE_RENDER_TARGET } };
        g_pd3dCommandList->ResourceBarrier(1, &barrier);
        
        g_pd3dCommandList->OMSetRenderTargets(1, &rtvHandle, FALSE, nullptr);
        g_pd3dCommandList->SetGraphicsRootSignature(g_pd3dRootSignature);

        // Bind Descriptor Heaps and Tables for Texture sampling
        ID3D12DescriptorHeap* heaps[] = { g_pd3dSrvDescHeap };
        g_pd3dCommandList->SetDescriptorHeaps(1, heaps);
        g_pd3dCommandList->SetGraphicsRootDescriptorTable(0, g_pd3dSrvDescHeap->GetGPUDescriptorHandleForHeapStart());
        
        // Viewport
        D3D12_RESOURCE_DESC bbDesc = pBackBuffer->GetDesc();
        D3D12_VIEWPORT vp = { 0, 0, (float)bbDesc.Width, (float)bbDesc.Height, 0, 1 };
        D3D12_RECT scissor = { 0, 0, (long)bbDesc.Width, (long)bbDesc.Height };
        g_pd3dCommandList->RSSetViewports(1, &vp);
        g_pd3dCommandList->RSSetScissorRects(1, &scissor);
        
        // Update Vertex Buffer
        Vertex* v = nullptr;
        g_pVertexBuffer->Map(0, nullptr, (void**)&v);
        
        int tri_count = 0;
        int vc = BuildUIMesh(v, 4096, (float)bbDesc.Width, (float)bbDesc.Height, show_crosshair, tri_count);
        int line_count = vc - tri_count; // Total - Triangles = Lines (since lines are added after)
        
        g_pVertexBuffer->Unmap(0, nullptr);
        
        g_pd3dCommandList->IASetVertexBuffers(0, 1, &g_VertexBufferView);

        if (tri_count > 0) {
            g_pd3dCommandList->SetPipelineState(g_pd3dPipelineStateFill);
            g_pd3dCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
            g_pd3dCommandList->DrawInstanced(tri_count, 1, 0, 0);
        }

        if (line_count > 0) {
            g_pd3dCommandList->SetPipelineState(g_pd3dPipelineState);
            g_pd3dCommandList->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_LINELIST);
            g_pd3dCommandList->DrawInstanced(line_count, 1, tri_count, 0); // Start at tri_count offset
        }
        
        if (log_frame) Log("[D3D12] Render End");
        
        // Transition back to present
        barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET;
        barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_PRESENT;
        g_pd3dCommandList->ResourceBarrier(1, &barrier);
        
        g_pd3dCommandList->Close();
        ID3D12CommandList* ppCommandLists[] = { g_pd3dCommandList };
        g_pCommandQueue->ExecuteCommandLists(1, ppCommandLists);
        
        pBackBuffer->Release();
    }

    inline HRESULT __stdcall hkPresent(IDXGISwapChain3* pSwapChain, UINT SyncInterval, UINT Flags) {
        static int frame_count = 0;
        bool log_frame = (frame_count < 60);
        frame_count++;
        
        if (log_frame) Log("[D3D12] Present Entry");

        EnsureInitialized(pSwapChain);
        RenderOverlay(pSwapChain, log_frame);

        if (log_frame) Log("[D3D12] Calling Original");
        return oPresent(pSwapChain, SyncInterval, Flags);
    }


    inline bool Initialize() {
        static bool s_bHooksInstalled = false;
        if (s_bHooksInstalled) return true;
        s_bHooksInstalled = true;

        Log("[Pyngine] D3D12 Init...\n");
        LuaEngine::Initialize();




        WNDCLASSEX wc = { 0 };
        wc.cbSize = sizeof(WNDCLASSEX);
        wc.lpfnWndProc = DefWindowProc;
        wc.hInstance = GetModuleHandle(nullptr);
        wc.lpszClassName = "D3D12Dummy";
        
        // Try to register class, if fails check if it exists
        if (!RegisterClassEx(&wc)) {
             if (GetLastError() != ERROR_CLASS_ALREADY_EXISTS) {
                 Log("[Pyngine] D3D12 RegisterClass Failed: %d\n", GetLastError());
                 return false;
             }
        }

        HWND hWnd = CreateWindow("D3D12Dummy", "Dummy", WS_OVERLAPPEDWINDOW, 0, 0, 10, 10, nullptr, nullptr, wc.hInstance, nullptr);
        if (!hWnd) {
             Log("[Pyngine] D3D12 CreateWindow Failed: %d\n", GetLastError());
             return false;
        }

        ID3D12Device* pDevice = nullptr;
        // Try creating device with minimum feature level needed for hooking (11_0 is fine), if fails try 12_0
        if (FAILED(D3D12CreateDevice(nullptr, D3D_FEATURE_LEVEL_11_0, __uuidof(ID3D12Device), (void**)&pDevice))) {
             if (FAILED(D3D12CreateDevice(nullptr, D3D_FEATURE_LEVEL_12_0, __uuidof(ID3D12Device), (void**)&pDevice))) {
                 Log("[Pyngine] D3D12CreateDevice Failed.\n");
                 DestroyWindow(hWnd);
                 // Don't unregister class if it existed before we started
                 return false;
             }
        }

        D3D12_COMMAND_QUEUE_DESC queueDesc = {};
        queueDesc.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
        ID3D12CommandQueue* pCommandQueue = nullptr;
        pDevice->CreateCommandQueue(&queueDesc, __uuidof(ID3D12CommandQueue), (void**)&pCommandQueue);

        IDXGIFactory4* pFactory = nullptr;
        CreateDXGIFactory(__uuidof(IDXGIFactory4), (void**)&pFactory);

        DXGI_SWAP_CHAIN_DESC scd = {};
        scd.BufferCount = 2;
        scd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        scd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        scd.OutputWindow = hWnd;
        scd.SampleDesc.Count = 1;
        scd.Windowed = TRUE;
        scd.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;

        IDXGISwapChain* pSwapChain = nullptr;
        pFactory->CreateSwapChain(pCommandQueue, &scd, &pSwapChain);
        
        if (pSwapChain && pCommandQueue) {
            void** pSwapChainVTable = *reinterpret_cast<void***>(pSwapChain);
            void** pQueueVTable = *reinterpret_cast<void***>(pCommandQueue);

            HookVTable(pSwapChainVTable, 8, (void*)hkPresent, (void**)&oPresent);
            HookVTable(pQueueVTable, 10, (void*)hkExecuteCommandLists, (void**)&oExecuteCommandLists);
            
            Log("[Pyngine] D3D12 Hooks Applied (Present=8, ECL=10).\n");
            
            pSwapChain->Release();
        }

        if (pFactory) pFactory->Release();
        if (pCommandQueue) pCommandQueue->Release();
        if (pDevice) pDevice->Release();
        DestroyWindow(hWnd);
        // UnregisterClass(wc.lpszClassName, wc.hInstance); // Keep class registered to avoid re-registration issues
        
        return true;
    }
}
