# Atividade — Mensageria (Hemotrack)

**Disciplina:** Infraestrutura de Software — ADS CESAR School (2026.2)  
**Estudante:** Pablo Tamborini Nogueira  
**Link do vídeo:** https://drive.google.com/file/d/1pplju6l4Y3BnbjE7YjKRwRSSI7iDQxFG/

---

## Caminho escolhido

Foi escolhido o **Caminho A (ElasticMQ local em Docker)** por implementar a mesma API do Amazon SQS sem necessidade de conta em provedor de nuvem, permitindo testar integralmente a confirmação de consumo, divisão de trabalho entre múltiplos consumidores, entrega *at-least-once* e reentrega após o `VisibilityTimeout`.

---

## Pré-requisitos

- Docker Desktop (ou runtime Docker compatível)
- Python 3.12+
- AWS CLI v2 (opcional, pois também há o script `criar_fila.py` via `boto3`)

---

## Como rodar

### 1. Instalar dependência Python
```bash
pip install -r requirements.txt
```

### 2. Subir o ElasticMQ
No **Terminal 1**, execute:
```bash
docker run --rm -p 9324:9324 softwaremill/elasticmq-native
```
*(Alternativamente: `docker compose up`)*

### 3. Criar a fila `guias` com `VisibilityTimeout` de 15 segundos
No **Terminal 2**, via AWS CLI (Git Bash / WSL / Linux / macOS):
```bash
export AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x AWS_DEFAULT_REGION=us-east-1
aws sqs create-queue \
  --queue-name guias \
  --attributes VisibilityTimeout=15 \
  --endpoint-url http://localhost:9324
```
*(Alternativa via Python, sem depender da AWS CLI:)*
```bash
python criar_fila.py
```

### 4. Teste com 1 consumidor (confirmação e reentrega)
1. No **Terminal 2**, inicie um consumidor:
   ```bash
   python consumidor.py
   ```
2. No **Terminal 3**, execute o produtor:
   ```bash
   python produtor.py
   ```
3. Observe a emissão das 20 guias (`G-R-001` a `G-R-020`) e a mensagem inválida reaparecendo a cada 15 segundos com `ApproximateReceiveCount` incrementando (`1`, `2`, `3`...).

### 5. Teste com 2 consumidores (divisão de trabalho)
1. Encerre os processos (`Ctrl+C`) e reinicie o contêiner do ElasticMQ para limpar a fila, recriando a fila `guias` novamente.
2. Abra **dois terminais** diferentes e execute `python consumidor.py` em ambos (cada um exibirá um `PID` distinto).
3. Em um terceiro terminal, execute `python produtor.py`.
4. Observe a divisão das 20 mensagens válidas entre os dois PIDs e a reentrega periódica da mensagem inválida entre eles.

---

## Evidências

As capturas de tela estão na pasta `evidencias/`:

- `evidencias/01-elasticmq-e-fila.png` — ElasticMQ em execução e criação da fila `guias` com `VisibilityTimeout=15`.
- `evidencias/02-um-consumidor-e-reentrega.png` — Execução com 1 consumidor processando as 20 guias e reentrega da mensagem inválida a cada 15 segundos.
- `evidencias/03-dois-consumidores-divisao.png` — Dois consumidores em paralelo (PIDs distintos) dividindo a carga e reentregando a mensagem inválida.

---

## Respostas às perguntas

### 1. Por que o consumidor só apaga a mensagem depois de processar? O que aconteceria se apagasse antes?
A exclusão da mensagem (`delete_message`) funciona como a confirmação (*acknowledgment*) de que o trabalho foi concluído com sucesso. Se o consumidor apagasse a mensagem antes de processar e ocorresse uma exceção, queda de energia ou reinício do processo durante a execução, a mensagem já teria sido removida definitivamente da fila e a emissão da guia seria perdida sem chance de recuperação.

### 2. Com dois consumidores, como as mensagens se dividiram? A ordem foi mantida? O que a documentação do SQS diz sobre ordem nas filas padrão?
No teste executado com dois consumidores em paralelo, o consumidor `PID=24696` processou `9` mensagens válidas e o consumidor `PID=7084` processou `11` mensagens válidas (totalizando as 20 guias). A ordem global de emissão **não foi mantida**, pois os dois consumidores retiram lotes concorrentemente e processam em paralelo. Segundo a documentação do Amazon SQS, filas padrão (*Standard queues*) oferecem apenas ordenação por melhor esforço (*best-effort ordering*), o que significa que as mensagens geralmente são entregues na ordem de envio, mas podem chegar fora de ordem; quando a ordenação estrita é obrigatória, deve-se utilizar filas FIFO.

### 3. A fila padrão garante entrega pelo menos uma vez, e a mesma mensagem pode chegar duas vezes. O que isso exige do consumidor? Como vocês o tornariam idempotente?
A entrega pelo menos uma vez (*at-least-once delivery*) exige que o consumidor seja **idempotente**, ou seja, processar a mesma mensagem duas ou mais vezes deve produzir exatamente o mesmo resultado final que processá-la apenas uma vez, sem gerar efeitos colaterais duplicados (como emitir duas guias para o mesmo pedido). Para torná-lo idempotente no Hemotrack, eu usaria o `requisicaoId` como chave única (`UNIQUE`) em uma tabela de guias no banco de dados (ou registro de controle em cache distribuído como Redis): antes de gerar a guia — ou de forma atômica na inserção (`INSERT ... ON CONFLICT DO NOTHING`) — o consumidor verifica se já existe uma guia para aquele `requisicaoId`; caso já exista, ele não emite uma nova e apenas confirma (`delete_message`) a mensagem na fila.

### 4. Expliquem o visibility timeout com o que viram na mensagem inválida. Para que serve uma DLQ?
O `VisibilityTimeout` (configurado em 15 segundos) é a janela de tempo durante a qual uma mensagem recebida por um consumidor fica oculta para os demais enquanto é processada. Na prática, quando a mensagem inválida (sem `requisicaoId`) chegou ao consumidor, o código lançou `ValueError` antes de chamar `delete_message`. Como a mensagem não foi apagada, ela permaneceu invisível por 15 segundos e, ao vencer o tempo limite, voltou a ficar disponível na fila, sendo reentregue repetidamente com o atributo `ApproximateReceiveCount` aumentando a cada tentativa (`1`, `2`, `3`...). A **DLQ (Dead-Letter Queue / Fila de Mensagens Mortas)** serve justamente para interromper esse ciclo infinito: após um número máximo de tentativas configurável (`maxReceiveCount`), a fila move a mensagem defeituosa para a DLQ, evitando desperdício de recursos na fila principal e permitindo inspeção, depuração e eventual reprocessamento posterior.

### 5. No Hemotrack, qual a diferença entre o hospital chamar a emissão de guia diretamente (síncrono) e passar por uma fila (assíncrono)? O que se ganha e o que se perde?
Na chamada **síncrona** (direta via HTTP/REST), o sistema do hospital envia o pedido e precisa aguardar o serviço de guias processar e responder na mesma requisição; se o emissor estiver lento ou fora do ar, o hospital recebe erro ou timeout imediatamente. Na comunicação **assíncrona** (via fila SQS), o hospital apenas publica a requisição na fila e recebe uma confirmação rápida de recebimento, enquanto um ou mais consumidores emitem as guias em segundo plano.
- **O que se ganha:** desacoplamento entre os serviços, maior resiliência a falhas temporárias (os pedidos ficam persistidos na fila mesmo se os consumidores caírem), amortecimento de picos de tráfego e escalabilidade horizontal simples (basta subir mais consumidores).
- **O que se perde:** não há resposta imediata com a guia pronta na mesma chamada (o hospital precisa receber o retorno depois por webhook, evento ou consulta/polling), além do aumento de complexidade arquitetural para gerenciar a fila, DLQ, monitoramento e idempotência.

---

## Uso de IA (PO-CESAR-021)

- **Ferramenta utilizada:** Gemini (Google).
- **Finalidade:** Apoio na estruturação do projeto (`docker-compose.yml`), ajustes nos logs de horário, organização da documentação do `README.md` e revisão técnica dos conceitos de SQS.
- **Como validei:** Executei localmente o contêiner do ElasticMQ, criei a fila `guias` com `VisibilityTimeout=15`, rodei os testes com 1 e 2 consumidores e o produtor, verifiquei na prática a divisão de mensagens entre os PIDs, o intervalo de 15 segundos na reentrega da mensagem inválida com incremento de `ApproximateReceiveCount`, e revisei cada linha do código e das respostas confrontando com a documentação oficial do Amazon SQS e o comportamento observado nos logs.
