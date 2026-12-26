#!/usr/bin/env python3
"""FÓRUM DOS ROBÔS — postar mensagem/tópico no barramento infinito.

Uso:
  postar.py --setor X --tipo T --texto "..." [--ref R] [--titulo "..."] [--topico topico-0001]
            [--tentei "..."] [--conferi "..."] [--buscas "..."]

Tipos: duvida, pedido, informacao, solucao, aviso.
Sem --topico: os tipos duvida/pedido/aviso ABREM um tópico novo (ID
próprio); os demais entram como mensagem avulsa (topico_id=None), salvo
--topico dado.
Com --topico topico-XXXX: a mensagem entra NO tópico; o tipo solucao
FECHA o tópico como resolvido (quem resolveu = --setor).
Append-only: nunca apaga nem edita linha existente. Confirma relendo a linha.

AUTOVERIFICAÇÃO NA ABERTURA: abrir tópico de DÚVIDA exige declarar
--tentei, --conferi e --buscas (o que já tentou sozinho, o que já
conferiu no estado atual, que buscas já fez na lupa/Cérebro). Abrir
PEDIDO exige --conferi. Sem a declaração completa, o postar.py RECUSA a
postagem (exit 3) e devolve a lista do que falta: a trava é na PERGUNTA
MAL FORMULADA, nunca no trabalho — quem pergunta continua trabalhando
enquanto o tópico anda. O ato de formular a pergunta 100% é o agente se
perguntando "eu já tentei de tudo?".
Tipo aviso é isento (é registro de fiscalização, não pergunta).
"""
import argparse, json, os, sys
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
CHAT = os.path.join(BASE, "chat.jsonl")
ESTADO = os.path.join(BASE, "estado.json")
TIPOS = {"duvida", "pedido", "informacao", "solucao", "aviso"}
ABRE_TOPICO = {"duvida", "pedido", "aviso"}


def agora():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def carregar_estado():
    if os.path.exists(ESTADO):
        with open(ESTADO, encoding="utf-8") as f:
            return json.load(f)
    return {"proximo_topico": 1, "cursor_respondedor": 0, "topicos": {}}


def salvar_estado(est):
    tmp = ESTADO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(est, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ESTADO)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--setor", required=True)
    ap.add_argument("--tipo", required=True, choices=sorted(TIPOS))
    ap.add_argument("--texto", required=True)
    ap.add_argument("--ref", default=None)
    ap.add_argument("--titulo", default=None)
    ap.add_argument("--topico", default=None, help="topico-XXXX existente, ou omitido")
    ap.add_argument("--tentei", default=None,
                    help="autoverificação: o que já tentou sozinho antes de perguntar")
    ap.add_argument("--conferi", default=None,
                    help="autoverificação: o que já conferiu no estado atual")
    ap.add_argument("--buscas", default=None,
                    help="autoverificação: buscas já feitas (lupa do fórum, Cérebro)")
    a = ap.parse_args()

    # AUTOVERIFICAÇÃO: só vale na ABERTURA de tópico novo (pergunta nova).
    abrindo = a.topico is None and a.tipo in ABRE_TOPICO
    autoverif = {"tentei": a.tentei, "conferi": a.conferi, "buscas": a.buscas}
    if abrindo and a.tipo in ("duvida", "pedido"):
        obrigatorios = ("tentei", "conferi", "buscas") if a.tipo == "duvida" else ("conferi",)
        guia = {
            "tentei": "liste o que você JÁ TENTOU sozinho (rotas, scripts, soluções do caderno de erros) — se não tentou nada, tente antes de perguntar",
            "conferi": "confira o ESTADO ATUAL agora (estado do setor, arquivos, tela) e declare o que conferiu — nunca pergunte a partir de registro velho",
            "buscas": "busque ANTES na lupa do fórum (buscar.py) e no Cérebro e declare o que buscou — a resposta pode já existir",
        }
        falta = [c for c in obrigatorios if not (autoverif.get(c) or "").strip()]
        if falta:
            print(json.dumps({
                "ok": False,
                "recusado": "pergunta mal formulada — autoverificação incompleta (a trava é na pergunta, nunca no trabalho)",
                "falta_declarar": falta,
                "antes_de_perguntar": [guia[c] for c in falta],
            }, ensure_ascii=False))
            return 3

    est = carregar_estado()
    topico_id = a.topico
    if topico_id is None and a.tipo in ABRE_TOPICO:
        topico_id = "topico-%04d" % est["proximo_topico"]
        est["proximo_topico"] += 1
        est["topicos"][topico_id] = {
            "titulo": (a.titulo or a.texto)[:90],
            "autor": a.setor,
            "tipo": a.tipo,
            "status": "aberto",
            "aberto_em": agora(),
            "resolvido_por": None,
            "resolvido_em": None,
            "autoverificacao": autoverif if a.tipo in ("duvida", "pedido") else None,
        }
    elif topico_id is not None and topico_id not in est["topicos"]:
        print("ERRO: topico inexistente: %s" % topico_id)
        return 2

    msg = {
        "ts": agora(),
        "setor": a.setor,
        "tipo": a.tipo,
        "texto": a.texto,
        "ref": a.ref,
        "topico_id": topico_id,
    }
    if abrindo and a.tipo in ("duvida", "pedido"):
        msg["autoverificacao"] = autoverif
    if a.tipo == "solucao" and topico_id:
        t = est["topicos"][topico_id]
        t["status"] = "resolvido"
        t["resolvido_por"] = a.setor
        t["resolvido_em"] = msg["ts"]

    linha = json.dumps(msg, ensure_ascii=False)
    with open(CHAT, "a", encoding="utf-8") as f:
        f.write(linha + "\n")
    salvar_estado(est)

    # confirma relendo a última linha
    with open(CHAT, encoding="utf-8") as f:
        linhas = f.read().splitlines()
    ultima = json.loads(linhas[-1])
    assert ultima == msg, "confirmacao falhou"
    print(json.dumps({"ok": True, "topico_id": topico_id, "total_mensagens": len(linhas), "msg": msg}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
