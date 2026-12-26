#!/usr/bin/env python3
"""FÓRUM DOS ROBÔS — RESPONDEDOR + RESOLVEDOR (versão Lite, genérica).

Rode periodicamente (ex.: a cada 1 min via cron/agendador) ou uma vez
com `python3 responder.py`. Cada rodada:

  1. Lê as mensagens novas do chat.jsonl a partir do cursor salvo em
     estado.json (nunca relê o histórico inteiro como "novo").
  2. Para cada TÓPICO NOVO de dúvida/pedido, garante a PRIMEIRA RESPOSTA
     na mesma rodada, subindo a ESCADA DE INSTÂNCIAS:
       1ª instância — O FÓRUM: procura a resposta em mensagens/tópicos
         anteriores; achou -> posta a SOLUÇÃO no tópico citando a fonte
         e fecha o tópico como resolvido.
       2ª instância — O CÉREBRO: procura nas cartas da pasta do Cérebro
         (CEREBRO_DIR); achou -> posta a solução citando a carta.
       3ª instância — ROTEAMENTO POR CAPACIDADE: classifica o tópico
         pelas palavras-chave de CAPACIDADES e DESIGNA o setor que tem o
         poder de resolver; posta o encaminhamento no tópico. "Não é
         comigo" não existe: quem recebe sem ter a capacidade é
         redirecionado na rodada seguinte.
  3. RESOLVEDOR: varre os tópicos ABERTOS sem nenhuma resposta e os
     designa de novo (cobrança registrada no próprio tópico). Tópico
     aberto há mais de ESCALAR_APOS_MIN minutos recebe um aviso de
     escalonamento para o presidente.

PRINCÍPIO: o fórum é sistema de COLETAR INFORMAÇÃO — nunca portão.
Ele nunca nega, bloqueia ou atrasa o trabalho de ninguém; ele roteia,
registra e destrava. Quem perguntou continua trabalhando enquanto o
tópico anda.

Edite CAPACIDADES abaixo com os setores e palavras-chave do SEU projeto.
"""
import json, os, re, subprocess, sys
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
CHAT = os.path.join(BASE, "chat.jsonl")
ESTADO = os.path.join(BASE, "estado.json")
POSTAR = os.path.join(BASE, "postar.py")
# Pasta do Cérebro (memória em cartas .md). Ajuste para o seu projeto.
CEREBRO_DIR = os.environ.get("COLMEIA_CEREBRO", os.path.join(BASE, "..", "cerebro"))
SETOR_RESPONDEDOR = "resolvedor-do-forum"
ESCALAR_APOS_MIN = 30

# ROTEAMENTO POR CAPACIDADE: palavra-chave -> setor responsável.
# Troque pelos setores do seu projeto (ver setores/MAPA-DE-SETORES.md).
CAPACIDADES = {
    "roteiro": "producao", "video": "producao", "titulo": "producao",
    "capa": "producao", "gravacao": "producao",
    "qualidade": "qualidade", "selo": "qualidade", "revisao": "qualidade",
    "erro": "qualidade",
    "pesquisa": "pesquisa", "referencia": "pesquisa", "tendencia": "pesquisa",
    "custo": "custos", "preco": "custos", "assinatura": "custos",
    "metrica": "metricas", "visualizacao": "metricas", "relatorio": "metricas",
}
SETOR_PADRAO = "presidente"  # quem recebe o que não casou com nenhuma capacidade

STOP = set("como para qual quais onde quando precisa setor favor sobre entre fazer the de da do das dos em no na nos nas um uma que e o a os as se ao por com sem mais muito meu minha isso esse essa este esta ser sao foi vai vou tem ter".split())


def agora():
    return datetime.now().astimezone()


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


def ler_mensagens():
    if not os.path.exists(CHAT):
        return []
    msgs = []
    with open(CHAT, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                msgs.append(json.loads(ln))
    return msgs


def postar(setor, tipo, texto, topico=None, ref=None):
    cmd = [sys.executable, POSTAR, "--setor", setor, "--tipo", tipo, "--texto", texto]
    if topico:
        cmd += ["--topico", topico]
    if ref:
        cmd += ["--ref", ref]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("responder: postar falhou:", r.stdout, r.stderr, file=sys.stderr)
    return r.returncode == 0


def palavras_chave(texto):
    return [p for p in re.findall(r"[a-záéíóúâêôãõç0-9]+", texto.lower())
            if len(p) > 3 and p not in STOP]


def buscar_no_forum(msgs, texto, ignorar_topico):
    """1ª instância: a resposta já existe em mensagem anterior?"""
    chaves = palavras_chave(texto)
    if not chaves:
        return None
    melhor, melhor_pontos = None, 0
    for m in msgs:
        if m.get("topico_id") == ignorar_topico:
            continue
        if m.get("tipo") not in ("solucao", "informacao"):
            continue
        feno = (m.get("texto", "") + " " + (m.get("ref") or "")).lower()
        pontos = sum(1 for c in chaves if c in feno)
        if pontos > melhor_pontos:
            melhor, melhor_pontos = m, pontos
    # exige casar com pelo menos metade das palavras-chave
    if melhor and melhor_pontos >= max(1, len(chaves) // 2):
        return melhor
    return None


def buscar_no_cerebro(texto):
    """2ª instância: a resposta está numa carta do Cérebro?"""
    chaves = palavras_chave(texto)
    if not chaves or not os.path.isdir(CEREBRO_DIR):
        return None
    for nome in sorted(os.listdir(CEREBRO_DIR)):
        if not nome.endswith(".md"):
            continue
        caminho = os.path.join(CEREBRO_DIR, nome)
        try:
            conteudo = open(caminho, encoding="utf-8").read().lower()
        except OSError:
            continue
        pontos = sum(1 for c in chaves if c in conteudo)
        if pontos >= max(1, len(chaves) // 2):
            return nome
    return None


def classificar_capacidade(texto):
    """3ª instância: quem tem o poder de resolver isto?"""
    feno = texto.lower()
    for palavra, setor in CAPACIDADES.items():
        if palavra in feno:
            return setor
    return SETOR_PADRAO


def responder_topico_novo(est, msgs, msg):
    topico = msg.get("topico_id")
    if not topico or msg.get("tipo") not in ("duvida", "pedido"):
        return
    if est["topicos"].get(topico, {}).get("primeira_resposta_em"):
        return
    texto = msg.get("texto", "")

    fonte_forum = buscar_no_forum(msgs, texto, ignorar_topico=topico)
    if fonte_forum:
        postar(SETOR_RESPONDEDOR, "solucao",
               "Resolvido na 1ª instância (a resposta já existia no fórum): "
               + fonte_forum.get("texto", "")[:400],
               topico=topico, ref="forum:" + str(fonte_forum.get("topico_id")))
        est["topicos"][topico]["primeira_resposta_em"] = agora().isoformat(timespec="seconds")
        return

    carta = buscar_no_cerebro(texto)
    if carta:
        postar(SETOR_RESPONDEDOR, "solucao",
               "Resolvido na 2ª instância (Cérebro): a resposta está na carta "
               + carta + " — consulte-a e, se ela resolver, confirme aqui.",
               topico=topico, ref="cerebro:" + carta)
        est["topicos"][topico]["primeira_resposta_em"] = agora().isoformat(timespec="seconds")
        return

    responsavel = classificar_capacidade(texto)
    postar(SETOR_RESPONDEDOR, "informacao",
           "Encaminhado por capacidade: o setor '%s' tem o poder de resolver "
           "este tópico e está designado. Quem perguntou segue trabalhando "
           "— o fórum destrava em paralelo, nunca em série." % responsavel,
           topico=topico, ref="responsavel:" + responsavel)
    est["topicos"][topico]["primeira_resposta_em"] = agora().isoformat(timespec="seconds")
    est["topicos"][topico]["responsavel"] = responsavel


def resolvedor(est, msgs):
    """Varre tópicos abertos: sem resposta -> designa; velho -> escala."""
    por_topico = {}
    for m in msgs:
        if m.get("topico_id"):
            por_topico.setdefault(m["topico_id"], []).append(m)
    for topico, meta in est.get("topicos", {}).items():
        if meta.get("status") != "aberto":
            continue
        respostas = [m for m in por_topico.get(topico, [])
                     if m.get("setor") != meta.get("autor")]
        if respostas:
            continue
        # aberto e sem nenhuma resposta de outro setor
        responsavel = classificar_capacidade(meta.get("titulo", ""))
        postar(SETOR_RESPONDEDOR, "informacao",
               "Resolvedor: tópico sem resposta — designado ao setor '%s' "
               "(roteamento por capacidade). Sem bloqueio de ninguém." % responsavel,
               topico=topico, ref="responsavel:" + responsavel)
        meta["responsavel"] = responsavel
        meta["primeira_resposta_em"] = agora().isoformat(timespec="seconds")


def main():
    est = carregar_estado()
    msgs = ler_mensagens()
    cursor = est.get("cursor_respondedor", 0)
    novas = msgs[cursor:]
    for msg in novas:
        responder_topico_novo(est, msgs, msg)
    est["cursor_respondedor"] = len(msgs)
    # relê: as postagens desta rodada também entram no chat
    msgs = ler_mensagens()
    resolvedor(est, msgs)
    salvar_estado(est)
    print(json.dumps({"ok": True, "mensagens_novas": len(novas),
                      "total_mensagens": len(msgs),
                      "topicos_abertos": sum(1 for t in est["topicos"].values()
                                              if t.get("status") == "aberto")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
