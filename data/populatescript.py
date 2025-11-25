import random 
from random import randint, choice, shuffle
from datetime import datetime, timedelta

# Dados base
aeroportos = [
    ('LIS', 'Aeroporto Humberto Delgado', 'Lisboa', 'Portugal'),
    ('OPO', 'Aeroporto Francisco Sá Carneiro', 'Porto', 'Portugal'),
    ('MAD', 'Adolfo Suárez Madrid-Barajas', 'Madrid', 'Espanha'),
    ('BCN', 'Josep Tarradellas Barcelona-El Prat', 'Barcelona', 'Espanha'),
    ('CDG', 'Charles de Gaulle', 'Paris', 'França'),
    ('ORY', 'Orly', 'Paris', 'França'),
    ('FRA', 'Frankfurt am Main', 'Frankfurt', 'Alemanha'),
    ('MUC', 'Munich', 'Munique', 'Alemanha'),
    ('AMS', 'Schiphol', 'Amesterdão', 'Países Baixos'),
    ('LHR', 'Heathrow', 'Londres', 'Reino Unido'),
    ('LGW', 'Gatwick', 'Londres', 'Reino Unido'),
]

avioes = [
    ('A320-001', 'Airbus A320'),
    ('A320-002', 'Airbus A320'),
    ('A320-003', 'Airbus A320'),
    ('B737-001', 'Boeing 737'),
    ('B737-002', 'Boeing 737'),
    ('B737-003', 'Boeing 737'),
    ('E190-001', 'Embraer 190'),
    ('E190-002', 'Embraer 190'),
    ('E190-003', 'Embraer 190'),
    ('E190-004', 'Embraer 190'),
]

model_assentos = {
    'Airbus A320': (30, 6),  # 30 filas, 6 lugares por fila (A-F)
    'Boeing 737': (28, 6),
    'Embraer 190': (25, 4),  # 4 lugares por fila (A-D)
}

def gerar_assentos(no_serie, modelo):
    filas, lugares_por_fila = model_assentos[modelo]
    primeira_classe_filas = max(1, int(filas * 0.1))
    letras = ['A', 'B', 'C', 'D', 'E', 'F'][:lugares_por_fila]
    assentos = []
    for fila in range(1, filas+1):
        for letra in letras:
            prim_classe = True if fila <= primeira_classe_filas else False
            lugar = f"{fila}{letra}"
            assentos.append((lugar, no_serie, prim_classe))
    return assentos

# -----------------------------------------------------------Gerar aeroportos-------------------------------------------------------------------
sql = []
sql.append("-- Aeroportos")
for codigo, nome, cidade, pais in aeroportos:
    sql.append(f"INSERT INTO aeroporto (codigo, nome, cidade, pais) VALUES ('{codigo}', '{nome}', '{cidade}', '{pais}');")

# -----------------------------------------------------------Gerar aviões-----------------------------------------------------------
sql.append("\n-- Aviões")
for no_serie, modelo in avioes:
    sql.append(f"INSERT INTO aviao (no_serie, modelo) VALUES ('{no_serie}', '{modelo}');")

# -----------------------------------------------------------Gerar assentos-----------------------------------------------------------
sql.append("\n-- Assentos")
for no_serie, modelo in avioes:
    for lugar, serie, prim_classe in gerar_assentos(no_serie, modelo):
        sql.append(f"INSERT INTO assento (lugar, no_serie, prim_classe) VALUES ('{lugar}', '{serie}', {prim_classe});")

# -------------------------------------------------Gerar voos (garantindo continuidade dos aviões e voos de retorno)-----------------------------------------------------------

sql.append("\n-- Voos")
voos = []
voo_id = 1

MIN_VOOS_POR_DIA = 5
DATA_INICIO = datetime(2025, 1, 1)
DATA_FIM = datetime(2025, 7, 31)
TEMPO_MINIMO_ESPERA = timedelta(minutes=45)
TEMPO_MINIMO_VOO = timedelta(hours=1, minutes=30)
TEMPO_MAXIMO_VOO = timedelta(hours=3, minutes=30)
DATA_LIMITE_VENDA = datetime(2025, 6, 16, 23, 59, 59)

aeroportos_cod = [a[0] for a in aeroportos]
plane_codes = [a[0] for a in avioes]
dias = (DATA_FIM - DATA_INICIO).days + 1

# Inicializar posição e última hora de chegada de cada avião
estado_avioes = {}
for i, (plane_code, _) in enumerate(avioes):
    estado_avioes[plane_code] = {
        "aeroporto": aeroportos_cod[i % len(aeroportos_cod)],
        "hora_disponivel": DATA_INICIO.replace(hour=6, minute=0)
    }

# Novo: Para cada aeroporto, lista de destinos obrigatórios (para garantir o voo de regresso)
destinos_obrigatorios = {aero: [] for aero in aeroportos_cod}

for dia in range(dias):
    data_base = DATA_INICIO + timedelta(days=dia)
    voos_hoje = 0
    usados_hoje = set()
    # Garante pelo menos MIN_VOOS_POR_DIA por dia
    while voos_hoje < MIN_VOOS_POR_DIA:
        # Escolhe avião disponível (não repetir avião no mesmo dia se possível)
        avioes_disp = [k for k in plane_codes if k not in usados_hoje]
        if not avioes_disp:
            avioes_disp = plane_codes
        plane_code = random.choice(avioes_disp)
        aeroporto_partida = estado_avioes[plane_code]["aeroporto"]

        # Gera hora de partida aleatória entre as 6h e as 22h, mas nunca antes do avião estar disponível
        hora_min = max(
            estado_avioes[plane_code]["hora_disponivel"],
            datetime.combine(data_base, datetime.min.time()) + timedelta(hours=6)
        )
        hora_max = datetime.combine(data_base, datetime.min.time()) + timedelta(hours=22)
        if hora_min > hora_max:
            # Se o avião só está disponível depois das 22h, salta para o próximo avião
            usados_hoje.add(plane_code)
            continue
        segundos_intervalo = int((hora_max - hora_min).total_seconds())
        segundos_aleatorios = random.randint(0, segundos_intervalo)
        hora_partida = hora_min + timedelta(seconds=segundos_aleatorios)

        # NOVO: Escolher destino, dando prioridade a destinos obrigatórios
        if destinos_obrigatorios[aeroporto_partida]:
            # Se há destinos obrigatórios, tem de ser o primeiro da lista
            chegada = destinos_obrigatorios[aeroporto_partida].pop(0)
        else:
            # Caso contrário, escolhe destino normalmente
            destinos_possiveis = [a for a in aeroportos_cod if a != aeroporto_partida]
            chegada = random.choice(destinos_possiveis)

        duracao = TEMPO_MINIMO_VOO + timedelta(minutes=random.randint(0, int((TEMPO_MAXIMO_VOO - TEMPO_MINIMO_VOO).total_seconds() // 60)))
        hora_chegada = hora_partida + duracao

        sql.append(f"INSERT INTO voo (id, no_serie, hora_partida, hora_chegada, partida, chegada) VALUES "
                   f"({voo_id}, '{plane_code}', '{hora_partida}', '{hora_chegada}', '{aeroporto_partida}', '{chegada}');")
        voos.append((voo_id, plane_code, aeroporto_partida, chegada, hora_partida, hora_chegada))

        # Atualiza estado do avião
        estado_avioes[plane_code]["aeroporto"] = chegada
        estado_avioes[plane_code]["hora_disponivel"] = hora_chegada + TEMPO_MINIMO_ESPERA
        voo_id += 1
        usados_hoje.add(plane_code)
        voos_hoje += 1

        # NOVO: Regista que o próximo voo a sair de 'chegada' tem de ir para 'aeroporto_partida'
        destinos_obrigatorios[chegada].append(aeroporto_partida)

# -----------------------------------------------------------Gerar vendas e bilhetes-----------------------------------------------------------

DATA_LIMITE_VENDA = datetime(2025, 6, 16, 23, 59, 59)
N_VENDAS = 10000
N_BILHETES = 35000

sql.append("\n-- Vendas e Bilhetes")
venda_id = 1
bilhete_id = 1

# Mapear assentos por avião
assentos_por_aviao = {}
for no_serie, modelo in avioes:
    assentos_por_aviao[no_serie] = gerar_assentos(no_serie, modelo)

bilhetes_usados = {}  # (voo_id, lugar, no_serie) -> True

# Parte 1: Garantir 1 bilhete de cada classe por voo
for voo in voos:
    voo_id, no_serie, partida, _, hora_partida, _ = voo
    assentos = assentos_por_aviao[no_serie]
    for prim_classe in [True, False]:
        assentos_classe = [
            (lugar, serie, cls) for (lugar, serie, cls) in assentos
            if serie == no_serie and ((prim_classe and cls == True) or (not prim_classe and cls == False))
            and (voo_id, lugar, serie) not in bilhetes_usados
        ]
        if not assentos_classe:
            continue
        lugar, serie, _ = random.choice(assentos_classe)
        bilhetes_usados[(voo_id, lugar, serie)] = True

        hora_max = min(DATA_LIMITE_VENDA, hora_partida - timedelta(hours=1))
        hora_min = datetime(2024, 1, 1, 8, 0, 0)
        if hora_max <= hora_min:
            continue
        delta = (hora_max - hora_min).total_seconds()
        segundos_aleatorios = random.randint(0, int(delta))
        hora_venda = hora_min + timedelta(seconds=segundos_aleatorios)

        nif = str(random.randint(100000000, 999999999))
        nome = f'Passageiro_{bilhete_id}'
        preco = round(random.uniform(100, 300), 2) if prim_classe else round(random.uniform(50, 150), 2)

        sql.append(f"INSERT INTO venda (nif_cliente, balcao, hora) VALUES ('{nif}', '{partida}', '{hora_venda}');")
        sql.append(f"INSERT INTO bilhete (voo_id, codigo_reserva, nome_passegeiro, preco, prim_classe, no_serie, lugar) VALUES "
                   f"({voo_id}, {venda_id}, '{nome}', {preco}, {True if prim_classe else False}, '{serie}', NULL);")
        if hora_partida <= DATA_LIMITE_VENDA:
            sql.append(f"UPDATE bilhete SET lugar = '{lugar}' WHERE voo_id = {voo_id} AND nome_passegeiro = '{nome}' AND no_serie = '{serie}';")

        bilhete_id += 1
        venda_id += 1

# Parte 2: Vendas e bilhetes extra até N_BILHETES

MAX_TENTATIVAS = 50
while venda_id <= N_VENDAS or bilhete_id <= N_BILHETES:
    num_bilhetes = random.randint(1, 5)
    bilhetes_esta_venda = 0
    nif = str(random.randint(100000000, 999999999))
    hora_max = DATA_LIMITE_VENDA
    hora_min = datetime(2024, 1, 1, 8, 0, 0)
    delta = (hora_max - hora_min).total_seconds()
    segundos_aleatorios = random.randint(0, int(delta))
    hora_venda = hora_min + timedelta(seconds=segundos_aleatorios)

    sql.append(f"INSERT INTO venda (nif_cliente, balcao, hora) VALUES ('{nif}', '{partida}', '{hora_venda}');")

    tentativas = 0
    while bilhetes_esta_venda < num_bilhetes and bilhete_id <= N_BILHETES and tentativas < MAX_TENTATIVAS:
        tentativas += 1
        voo = random.choice(voos)
        voo_id, no_serie, _, _, hora_partida, _ = voo
        assentos = assentos_por_aviao[no_serie]
        shuffle(assentos)

        for lugar, serie, cls in assentos:
            prim_classe = (cls == True)
            key = (voo_id, lugar, serie)
            if serie == no_serie and key not in bilhetes_usados:
                hora_max = min(DATA_LIMITE_VENDA, hora_partida - timedelta(hours=1))
                if hora_max <= hora_min:
                    break
                delta = (hora_max - hora_min).total_seconds()
                segundos_aleatorios = random.randint(0, int(delta))
                hora_venda_local = hora_min + timedelta(seconds=segundos_aleatorios)

                preco = round(random.uniform(100, 300), 2) if prim_classe else round(random.uniform(50, 150), 2)
                nome = f'Passageiro_{bilhete_id}'
                sql.append(f"INSERT INTO bilhete (voo_id, codigo_reserva, nome_passegeiro, preco, prim_classe, no_serie, lugar) VALUES "
                           f"({voo_id}, {venda_id}, '{nome}', {preco}, {True if prim_classe else False}, '{serie}', NULL);")
                if hora_partida <= DATA_LIMITE_VENDA:
                    sql.append(f"UPDATE bilhete SET lugar = '{lugar}' WHERE voo_id = {voo_id} AND nome_passegeiro = '{nome}' AND no_serie = '{serie}';")
                bilhetes_usados[key] = True
                bilhetes_esta_venda += 1
                bilhete_id += 1
                break  # sair do loop de assentos
    venda_id += 1

# Guardar em ficheiro
with open("populate.sql", "w", encoding="utf-8") as f:
    f.write('\n'.join(sql))

print("Ficheiro populate.sql gerado com sucesso!")

# PARA APAGAR TUDO:
"""
DROP TABLE IF EXISTS bilhete CASCADE;
DROP TABLE IF EXISTS venda CASCADE;
DROP TABLE IF EXISTS voo CASCADE;
DROP TABLE IF EXISTS assento CASCADE;
DROP TABLE IF EXISTS aviao CASCADE;
DROP TABLE IF EXISTS aeroporto CASCADE;
"""