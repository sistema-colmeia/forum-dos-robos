#!/usr/bin/env python3
"""FÓRUM DOS ROBÔS — a LUPA.

Uso:
  buscar.py termo1 [termo2 ...]     busca textual (case-insensitive, TODOS os termos)
  buscar.py --topico topico-0001    mostra o TÓPICO INTEIRO (pergunta + respostas + solução)
  buscar.py --abertos               lista tópicos abertos (sem solução)

Retorna as mensagens que casam, mais recentes primeiro, com o tempo de busca medido.
"""
import argparse, json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
CHAT = os.path.join(BASE, "chat.jsonl")
ESTADO = os.path.join(BASE, "estado.json")


def ler_tudo():
    if not os.path.exists(CHAT):
        return []
    msgs = []
    with open(CHAT, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                msgs.append(json.loads(ln))
    return msgs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("termos", nargs="*")
    ap.add_argument("--topico", default=None)
    ap.add_argument("--abertos", action="store_true")
    ap.add_argument("--limite", type=int, default=30)
    a = ap.parse_args()
    t0 = time.time()
    msgs = ler_tudo()

    if a.topico:
        do_topico = [m for m in msgs if m.get("topico_id") == a.topico]
        est = json.load(open(ESTADO, encoding="utf-8")) if os.path.exists(ESTADO) else {"topicos": {}}
        meta = est.get("topicos", {}).get(a.topico)
        print(json.dumps({"topico": a.topico, "meta": meta, "mensagens": do_topico,
                          "tempo_busca_s": round(time.time() - t0, 4)}, ensure_ascii=False, indent=1))
        return 0

    if a.abertos:
        est = json.load(open(ESTADO, encoding="utf-8")) if os.path.exists(ESTADO) else {"topicos": {}}
        abertos = {k: v for k, v in est.get("topicos", {}).items() if v.get("status") == "aberto"}
        print(json.dumps({"topicos_abertos": abertos, "tempo_busca_s": round(time.time() - t0, 4)},
                         ensure_ascii=False, indent=1))
        return 0

    if not a.termos:
        print("ERRO: informe termos ou --topico/--abertos")
        return 2
    termos = [t.lower() for t in a.termos]
    achados = []
    for m in msgs:
        feno = (m.get("texto", "") + " " + (m.get("ref") or "") + " " + m.get("setor", "")).lower()
        if all(t in feno for t in termos):
            achados.append(m)
    achados.reverse()  # mais recentes primeiro
    print(json.dumps({"termos": a.termos, "encontrados": len(achados),
                      "resultados": achados[:a.limite],
                      "tempo_busca_s": round(time.time() - t0, 4)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
