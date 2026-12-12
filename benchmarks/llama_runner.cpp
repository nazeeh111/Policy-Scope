// Optional offline, forced-choice benchmark runner for llama.cpp b13085.
// Protocol: "count N\n" or "score N\n" followed by exactly N UTF-8 prompt bytes.
#include "llama.h"
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

int main(int argc, char **argv) {
    const bool tokenize = argc == 4 && std::string(argv[3]) == "--tokens";
    if (argc != 3 && !tokenize) {
        std::cerr << "usage: llama_runner model.gguf backend-directory [--tokens]\n";
        return 1;
    }
    ggml_backend_load_all_from_path(argv[2]);
    llama_backend_init();
    auto mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    mp.vocab_only = tokenize;
    auto *model = llama_model_load_from_file(argv[1], mp);
    if (!model) return 2;
    auto *vocab = llama_model_get_vocab(model);
    auto cp = llama_context_default_params();
    cp.n_ctx = 8192;
    cp.n_batch = 512;
    cp.n_threads = cp.n_threads_batch = 4;
    auto *ctx = tokenize ? nullptr : llama_init_from_model(model, cp);
    if (!tokenize && !ctx) return 3;
    llama_token labels[3];
    for (int i = 0; i < 3; ++i) {
        char option = 'A' + i;
        if (llama_tokenize(vocab, &option, 1, &labels[i], 1, false, false) != 1) return 4;
    }
    std::string kind;
    int size;
    while (std::cin >> kind >> size) {
        if (size < 1 || size > 10000000 || std::cin.get() != '\n') return 5;
        std::string prompt(size, ' ');
        if (!std::cin.read(prompt.data(), size)) return 6;
        std::vector<llama_token> tokens(size + 16);
        int n = llama_tokenize(vocab, prompt.data(), size, tokens.data(), tokens.size(), false, true);
        if (n < 1) return 7;
        if (kind == "count") {
            std::cout << n << std::endl;
            continue;
        }
        if (tokenize) {
            if (kind != "tokens") return 8;
            for (auto tok : labels) std::cout << tok << " ";
            for (int j=0; j<n; ++j) std::cout << tokens[j] << (j+1<n ? " " : "\n");
            std::cout.flush();
            continue;
        }
        if (kind != "score" || n >= (int)llama_n_ctx(ctx)) return 8;
        auto start = std::chrono::steady_clock::now();
        llama_memory_clear(llama_get_memory(ctx), true);
        for (int i = 0; i < n; i += 512) {
            auto batch = llama_batch_get_one(tokens.data() + i, std::min(512, n - i));
            if (llama_decode(ctx, batch)) return 9;
        }
        float *logits = llama_get_logits_ith(ctx, -1);
        if (!logits) return 10;
        std::chrono::duration<double> elapsed = std::chrono::steady_clock::now() - start;
        std::cout << n;
        for (auto tok : labels) {
            if (!std::isfinite(logits[tok])) return 11;
            std::cout << " " << logits[tok];
        }
        std::cout << " " << elapsed.count() << std::endl;
    }
    if (ctx) llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
}
