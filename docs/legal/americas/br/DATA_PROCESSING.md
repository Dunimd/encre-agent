# Processamento de Dados — Brasil

**Última atualização:** 29 de dezembro de 2026 · **Versão:** 0.5.1

**Âmbito de aplicação:** Este documento descreve como a Dunimd trata dados pessoais na operação do Encre Agent e dos demais serviços da Dunimd para usuários no Brasil, complementando o [Aviso de Privacidade](PRIVACY.md). Para usuários no Brasil, esta versão em português é a aplicável e prevalece sobre qualquer tradução.

> **Documentos relacionados:** [Aviso de Privacidade](PRIVACY.md) · [Termos de Serviço](TERMS.md) · [Contrato do Usuário](USER_AGREEMENT.md) · [Privacidade de Crianças e Adolescentes](MINORS_PRIVACY.md) · [Diretrizes de Conteúdo](CONTENT_GUIDELINES.md)

## Índice

1. [Âmbito, papéis e relação com o Aviso de Privacidade](#1-âmbito-papéis-e-relação-com-o-aviso-de-privacidade)
2. [Arquitetura e fluxos de dados](#2-arquitetura-e-fluxos-de-dados)
3. [Categorias de dados e finalidades](#3-categorias-de-dados-e-finalidades)
4. [Processamento por serviço](#4-processamento-por-serviço)
5. [Telemetria, diagnósticos e opt-in](#5-telemetria-diagnósticos-e-opt-in)
6. [Operadores e terceiros](#6-operadores-e-terceiros)
7. [Transferências internacionais](#7-transferências-internacionais)
8. [Medidas de segurança](#8-medidas-de-segurança)
9. [Retenção e exclusão](#9-retenção-e-exclusão)
10. [Solicitações de direitos](#10-solicitações-de-direitos)
11. [Alterações e contato](#11-alterações-e-contato)

---

## 1. Âmbito, papéis e relação com o Aviso de Privacidade

1.1 Este documento descreve o ciclo de vida do tratamento de dados nos Serviços e complementa o [Aviso de Privacidade](PRIVACY.md). Em caso de conflito, prevalece o Aviso de Privacidade e, sobretudo, a LGPD.

1.2 **Papéis:** quanto aos dados de conta, faturamento, suporte e telemetria opcional, a Dunimd atua como **controladora**. Quanto aos dados que um cliente empresarial lhe confia para prestar um serviço, a Dunimd atua como **operadora** conforme o contrato empresarial (DPA) aplicável.

1.3 **Arquitetura local-first:** o Encre Agent processa localmente definições de agentes, prompts, respostas, histórico, memória, configurações, chaves de API e integrações. A Dunimd não recebe esses dados pelo uso local.

1.4 **DPA empresarial:** clientes de Dunimd Enterprise, Dunimd Cloud ou PiscesLx podem firmar acordo de processamento de dados que detalhe instruções, suboperadores, medidas de segurança e auditoria. Em caso de conflito com este documento, prevalece o DPA assinado.

1.5 **Marco legal:** LGPD (Lei nº 13.709/2018), Marco Civil da Internet (Lei nº 12.965/2014), CDC e ECA. Autoridade: ANPD; consumo: Procon e Senacon.

## 2. Arquitetura e fluxos de dados

2.1 **Modo local (padrão):** o motor nativo em Rust (Encre Agent Core), a biblioteca de agentes em Python (Encre Agent Harness) e o aplicativo de desktop (Encre Agent Desktop) são executados no dispositivo. Os dados não saem do equipamento.

2.2 **Funções na nuvem (opt-in):** quando o usuário ativa PiscesLx, Dunimd Cloud, sincronização ou uma conta, os dados necessários são transmitidos por TLS 1.2 ou superior à infraestrutura da Dunimd.

2.3 **Provedores configurados pelo usuário:** quando o usuário conecta um dos 53 provedores de LLM, uma das 28 integrações de chat ou um complemento dos 256 disponíveis, o conteúdo é transmitido **diretamente do dispositivo** ao provedor. A Dunimd não atua como intermediária nem recebe cópia.

2.4 **Inferência hospedada:** no PiscesLx ou Dunimd Cloud, prompts e respostas **não são armazenados em servidores por padrão**. Os metadados limitados são carimbos de data e hora, identificadores de modelo, contagem de tokens, latência e códigos de erro.

2.5 **Telemetria:** desativada por padrão; só é enviada se o usuário a ativar expressamente. Não inclui teclas digitadas, capturas de tela, área de transferência nem histórico completo.

2.6 **Suporte:** o usuário pode enviar voluntariamente registros, capturas ou descrições ao Dunimd Support; tratamos apenas o necessário para atender a solicitação.

## 3. Categorias de dados e finalidades

| Categoria | Exemplos | Finalidades | Base legal | Destinatários |
|---|---|---|---|---|
| Conta | Nome, e-mail, identificador | Criar e administrar a conta, autenticação | Contrato | Dunimd, provedores de autenticação |
| Faturamento | Plano, pagamentos, comprovantes | Cobrança, faturamento, obrigações fiscais | Contrato e obrigação legal | Processadores de pagamento, autoridades fiscais |
| Suporte | Mensagens, diagnósticos anexados | Atendimento e melhoria do suporte | Contrato / consentimento | Dunimd Support |
| Telemetria opcional | Uso agregado, erros | Melhoria do produto, confiabilidade | Consentimento (opt-in) | Dunimd |
| Metadados de inferência | Timestamp, modelo, tokens, latência, erro | Operação, segurança, faturamento | Contrato | Dunimd |
| Segurança | IP, agente de usuário, registros | Prevenção de abuso, segurança | Legítimo interesse / obrigação legal | Dunimd |
| Conteúdo local | Prompts, respostas, histórico, memória | Uso local pelo usuário | Não aplicável (no dispositivo) | Nenhum (salvo ação do usuário) |

3.1 Não coletamos dados sensíveis no uso comum. Se o usuário os inserir em um prompt, permanecem em seu dispositivo, salvo se ele ativar uma função na nuvem.

3.2 Não vendemos dados pessoais nem os usamos para publicidade comportamental de crianças e adolescentes.

## 4. Processamento por serviço

4.1 **Encre Agent:** processamento local-first. Os dados do usuário permanecem no dispositivo. Só se conecta à nuvem se o usuário ativar ou configurar um provedor. Licença Apache 2.0.

4.2 **PiscesLx:** hospedagem de LLM, ajuste fino e inferência hospedada. Trata dados de conta, faturamento, metadados de inferência e, se o usuário enviar dados para ajuste fino, o conjunto de dados correspondente sob o contrato aplicável. Não usa conteúdo de clientes para treinar modelos base sem opt-in separado.

4.3 **Dunimd Enterprise:** soluções empresariais com contrato, DPA e configuração de segurança específicos. A Dunimd atua como operadora quanto aos dados que o cliente lhe confia.

4.4 **StadionOS:** plataforma de sistemas operacionais e ambientes de execução. Trata dados de conta e telemetria opcional; os dados de execução permanecem no ambiente do cliente, salvo configuração em contrário.

4.5 **Dunimd Cloud:** infraestrutura e serviços gerenciados. Trata dados de conta, faturamento, registros de segurança e metadados operacionais; o conteúdo depende das funções contratadas.

4.6 **Dunimd Studio:** ferramentas de criação e desenvolvimento. Trata dados de conta, projetos e telemetria opcional; os projetos locais permanecem no dispositivo do usuário.

4.7 **Dunimd Support:** atendimento ao cliente. Trata dados de contato, conteúdo da solicitação e diagnósticos anexados, apenas para resolver o caso e melhorar o suporte.

4.8 As integrações de chat e os complementos de terceiros regem-se pela política do terceiro; a Dunimd não recebe o conteúdo transmitido diretamente pelo usuário.

## 5. Telemetria, diagnósticos e opt-in

5.1 A telemetria está **desativada por padrão** e requer ação afirmativa do usuário (opt-in). Pode ser desativada a qualquer momento.

5.2 **Não coletamos** teclas digitadas, capturas de tela, conteúdo da área de transferência, histórico completo de conversas, prompts ou respostas na telemetria.

5.3 Os diagnósticos incluem, no máximo, tipo de dispositivo, versão do aplicativo, versão do sistema operacional, eventos de erro e métricas de desempenho agregadas.

5.4 A telemetria é usada para melhorar a confiabilidade, o desempenho e a experiência do usuário. Não é usada para publicidade comportamental nem vendida.

5.5 O usuário pode revisar quais dados são enviados e solicitar informações escrevendo para dunimd@outlook.com.

## 6. Operadores e terceiros

6.1 **Categorias de operadores:** hospedagem em nuvem, processamento de pagamentos, autenticação, suporte, e-mail transacional, segurança e análise de erros. Todos operam sob contrato com obrigações de confidencialidade, segurança e uso limitado às instruções da Dunimd.

6.2 **Provedores configurados pelo usuário:** recebem o conteúdo diretamente do dispositivo. A Dunimd não é intermediária nem operadora nessa relação; o usuário contrata com o provedor conforme seus termos.

6.3 **Empresas:** os clientes empresariais podem designar seus próprios operadores e suboperadores mediante o DPA.

6.4 **Lista de operadores:** o usuário ou cliente pode solicitar a lista atualizada de categorias e localizações de operadores escrevendo para dunimd@outlook.com com o assunto "Processamento de Dados".

6.5 **Autoridades:** podemos divulgar dados quando exigido por ordem ou requerimento válido conforme a lei brasileira, limitando-nos ao estritamente necessário.

6.6 **Transferência de negócio:** em fusão, aquisição ou reorganização, os dados podem ser transferidos ao sucessor sob condições equivalentes e com aviso, conforme a LGPD.

## 7. Transferências internacionais

7.1 **Modo local:** não há transferência internacional porque os dados permanecem no dispositivo do usuário.

7.2 **Provedores configurados pelo usuário:** a transmissão é direta do dispositivo ao provedor, sob decisão do usuário e a política do provedor.

7.3 **Transferências da Dunimd:** quando utilizamos operadores fora do Brasil, o fazemos com base nos mecanismos do **art. 33 da LGPD**, como decisão de adequação da ANPD, cláusulas contratuais específicas, normas corporativas globais, consentimento do titular ou outra hipótese legal aplicável. Avaliamos a proteção de dados no país de destino.

7.4 Informaremos as categorias de destinatários e os países quando a lei exigir ou o usuário solicitar.

7.5 O usuário pode solicitar informações sobre as transferências que o afetem escrevendo para dunimd@outlook.com com o assunto "Privacidade".

## 8. Medidas de segurança

8.1 **Em trânsito:** TLS 1.2 ou superior em todas as conexões com a infraestrutura da Dunimd.

8.2 **Em repouso:** chaves de API cifradas com AES-256-GCM; cifragem de discos e bancos de dados na infraestrutura da Dunimd conforme a função.

8.3 **Acesso:** privilégios mínimos, autenticação reforçada para pessoal, segregação de funções e revisão periódica de acessos.

8.4 **Auditoria:** registros de auditoria de acessos e alterações administrativas, conservados conforme a seção 9.

8.5 **Vulnerabilidades:** gestão de patches, testes de segurança e divulgação responsável conforme nosso [aviso de segurança](../../../SECURITY.md).

8.6 **Incidentes:** em caso de incidente relevante, comunicaremos à ANPD e aos titulares afetados conforme as regras da ANPD e, quando aplicável, em até 3 dias úteis, com medidas de mitigação e recomendações.

8.7 **Usuários:** devem proteger seus dispositivos, credenciais e backups. Os dados armazenados apenas no dispositivo estão sob seu controle.

## 9. Retenção e exclusão

| Categoria | Prazo orientativo | Ao final |
|---|---|---|
| Dados de conta | Duração da relação | Exclusão ou anonimização |
| Faturamento | Até 5 anos após a relação, conforme obrigações fiscais | Exclusão segura |
| Suporte | Até 3 anos após o encerramento do atendimento | Exclusão |
| Telemetria opcional | Até 12 meses | Agregação ou exclusão |
| Metadados de inferência | Até 90 dias | Exclusão |
| Registros de segurança | Até 12 meses, salvo exigência legal aplicável | Exclusão |
| Backups | Máximo 90 dias adicionais | Exclusão segura |

9.1 Os dados locais são excluídos pelo próprio aplicativo ou pelo dispositivo do usuário.

9.2 As solicitações de exclusão de dados na nuvem são atendidas conforme a seção 10.

9.3 Os backups não são usados para outras finalidades e são eliminados de forma segura ao fim do prazo.

## 10. Solicitações de direitos

10.1 O usuário pode exercer os direitos do **art. 18 da LGPD**, incluindo confirmação, acesso, correção, anonimização, bloqueio, eliminação, portabilidade, informação sobre compartilhamento e revogação do consentimento, conforme o [Aviso de Privacidade](PRIVACY.md).

10.2 **Procedimento:** envie sua solicitação para **dunimd@outlook.com** com o assunto "Privacidade", informando nome, meio de contato, direito pretendido e dados que permitam identificar a conta. Podemos solicitar verificação de identidade sem coletar mais do que o necessário.

10.3 **Prazo:** responderemos em até **15 dias**, conforme o art. 19 da LGPD, prorrogável por justificativa fundamentada. Se procedente, a faremos efetiva nos prazos legais aplicáveis.

10.4 **Reclamações:** se não estiver satisfeito, você pode reclamar à **ANPD** ou, em matéria de consumo, aos órgãos de defesa do consumidor, como o **Procon** e a **Senacon**.

10.5 As solicitações empresariais podem ser geridas mediante o DPA aplicável.

## 11. Alterações e contato

11.1 Podemos atualizar este documento. Alterações relevantes serão notificadas com pelo menos **30 dias** de antecedência por aviso no aplicativo ou por e-mail.

11.2 **Contato:** dunimd@outlook.com (assunto "Processamento de Dados" ou "Privacidade") · https://dunimd.com · Segurança: [aviso de segurança](../../../SECURITY.md).

11.3 **Idioma:** a versão em português prevalece para usuários no Brasil.

11.4 Este documento não constitui assessoria jurídica. A LGPD e demais leis brasileiras obrigatórias prevalecem sobre qualquer disposição deste documento.

---

*Este documento integra o [Contrato do Usuário](USER_AGREEMENT.md) e deve ser lido em conjunto com o Aviso de Privacidade; não constitui assessoria jurídica. A legislação local obrigatória prevalece sobre qualquer disposição deste documento.*
