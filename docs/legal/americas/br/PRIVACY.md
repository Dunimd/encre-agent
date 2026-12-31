# Aviso de Privacidade — Brasil

**Última atualização:** 29 de dezembro de 2026 · **Versão:** 0.5.1

**Âmbito de aplicação:** Este aviso se aplica ao tratamento de dados pessoais de usuários localizados no Brasil que utilizam os serviços da Dunimd (os "Serviços"), incluindo o Encre Agent. Para usuários no Brasil, esta versão em português é a versão aplicável e prevalece sobre qualquer tradução.

> **Documentos relacionados:** [Termos de Serviço](TERMS.md) · [Contrato do Usuário](USER_AGREEMENT.md) · [Privacidade de Crianças e Adolescentes](MINORS_PRIVACY.md) · [Diretrizes de Conteúdo](CONTENT_GUIDELINES.md) · [Processamento de Dados](DATA_PROCESSING.md)

## Índice

1. [Marco legal e âmbito](#1-marco-legal-e-âmbito)
2. [Controlador, contato e definições-chave](#2-controlador-contato-e-definições-chave)
3. [Dados pessoais que coletamos e fontes](#3-dados-pessoais-que-coletamos-e-fontes)
4. [Finalidades e bases legais](#4-finalidades-e-bases-legais)
5. [Arquitetura local-first e dados no dispositivo](#5-arquitetura-local-first-e-dados-no-dispositivo)
6. [Compartilhamento, operadores e terceiros](#6-compartilhamento-operadores-e-terceiros)
7. [Transferências internacionais](#7-transferências-internacionais)
8. [Retenção e exclusão](#8-retenção-e-exclusão)
9. [Segurança e resposta a incidentes](#9-segurança-e-resposta-a-incidentes)
10. [Seus direitos e como exercê-los](#10-seus-direitos-e-como-exercê-los)
11. [Divulgações específicas sobre inteligência artificial](#11-divulgações-específicas-sobre-inteligência-artificial)
12. [Privacidade de crianças e adolescentes](#12-privacidade-de-crianças-e-adolescentes)
13. [Alterações, reclamações e contato](#13-alterações-reclamações-e-contato)

---

## 1. Marco legal e âmbito

1.1 Este aviso é emitido em conformidade com a **Lei Geral de Proteção de Dados Pessoais (LGPD, Lei nº 13.709/2018)**, com o **Marco Civil da Internet (Lei nº 12.965/2014)**, com o **Código de Defesa do Consumidor (CDC, Lei nº 8.078/1990)** e com o **Estatuto da Criança e do Adolescente (ECA, Lei nº 8.069/1990)**.

1.2 A autoridade fiscalizadora competente é a **Autoridade Nacional de Proteção de Dados (ANPD)**. Reclamações de consumo podem ser apresentadas aos órgãos de defesa do consumidor, como o **Procon** e a **Secretaria Nacional do Consumidor (Senacon)**.

1.3 Este aviso complementa os [Termos de Serviço](TERMS.md), o [Contrato do Usuário](USER_AGREEMENT.md), as [Diretrizes de Conteúdo](CONTENT_GUIDELINES.md), a [Privacidade de Crianças e Adolescentes](MINORS_PRIVACY.md) e o [Processamento de Dados](DATA_PROCESSING.md). Em caso de conflito, prevalece a lei brasileira obrigatória; entre nossos documentos, aplica-se a ordem de prevalência indicada no Contrato do Usuário.

## 2. Controlador, contato e definições-chave

| Item | Informação |
|---|---|
| Controlador | Dunimd |
| Contato de privacidade (encarregado/DPO) | dunimd@outlook.com (assunto "Privacidade") |
| Site | https://dunimd.com |
| Repositórios | https://github.com/Dunimd/encre-agent · https://gitee.com/dunimd/encre-agent |
| Segurança | [Aviso de segurança](../../../SECURITY.md) (`docs/SECURITY.md`) |
| Serviços | Encre Agent, PiscesLx, Dunimd Enterprise, StadionOS, Dunimd Cloud, Dunimd Studio e Dunimd Support |

2.1 **Dados pessoais:** qualquer informação que identifique ou possa identificar uma pessoa natural (por exemplo, nome, e-mail, dados de faturamento ou identificadores de conta).

2.2 **Dados pessoais sensíveis:** dados sobre origem racial ou étnica, convicção religiosa, opinião política, filiação a sindicato ou organização religiosa, filosófica ou política, dado referente à saúde ou à vida sexual, dado genético ou biométrico. O uso comum do Encre Agent não exige dados sensíveis.

2.3 **Operador:** terceiro que trata dados pessoais em nome da Dunimd e conforme suas instruções. **Terceiro:** provedor escolhido pelo usuário que recebe conteúdo diretamente do dispositivo.

2.4 **Local-first:** arquitetura em que os dados do usuário residem principalmente em seu próprio dispositivo e só saem dele quando o usuário ativa uma função na nuvem ou configura um provedor externo.

## 3. Dados pessoais que coletamos e fontes

3.1 **Dados de conta e faturamento:** nome, e-mail, identificador de conta, plano contratado, histórico de pagamentos e comprovantes, coletados diretamente do usuário ao criar uma conta ou contratar um serviço pago (por exemplo, PiscesLx ou Dunimd Cloud).

3.2 **Dados de suporte:** conteúdo das mensagens enviadas ao Dunimd Support, diagnósticos que o usuário decida anexar e dados de contato, coletados do usuário.

3.3 **Telemetria opcional:** métricas de uso e diagnóstico **somente se o usuário a ativar expressamente** (opt-in). Está desativada por padrão. Não inclui teclas digitadas, capturas de tela, conteúdo da área de transferência nem o histórico completo de conversas.

3.4 **Metadados de inferência hospedada:** quando se usa PiscesLx ou Dunimd Cloud para inferência, tratamos apenas carimbos de data e hora, identificadores de modelo, contagem de tokens, latência e códigos de erro. Os prompts e as respostas **não são armazenados em servidores por padrão**.

3.5 **Dados técnicos:** endereço IP, agente de usuário e registros de segurança gerados pelo servidor quando o usuário se conecta a uma função na nuvem, tratados para segurança e operação.

3.6 **Conteúdo local:** definições de agentes, prompts, respostas, histórico, memória, configurações, chaves de API e integrações permanecem no dispositivo do usuário, salvo se ele ativar uma função na nuvem ou um provedor configurado por ele.

3.7 **Não coletamos dados sensíveis** no uso comum dos Serviços. Se o usuário inserir voluntariamente dados sensíveis em um prompt, isso ocorre sob sua responsabilidade e tais informações não são transmitidas à Dunimd, salvo se o usuário ativar uma função na nuvem.

## 4. Finalidades e bases legais

4.1 **Finalidades primárias (necessárias):** prestar os Serviços solicitados, criar e administrar contas, processar pagamentos e faturamento, oferecer suporte, manter a segurança e prevenir fraudes, e cumprir obrigações legais. Bases legais (art. 7º da LGPD): execução de contrato e cumprimento de obrigação legal ou regulatória.

4.2 **Finalidades secundárias (opcionais):** estatísticas agregadas de uso para melhorar o produto e comunicações comerciais sobre produtos da Dunimd. Somente são realizadas com **consentimento expresso** do usuário, que pode ser revogado a qualquer momento sem prejuízo da prestação do Serviço.

4.3 **Consentimento:** o usuário pode conceder ou negar consentimento para finalidades secundárias por mecanismos claros no aplicativo ou por e-mail. A revogação é tratada conforme a seção 10.

4.4 **Legítimo interesse:** quando a lei permitir, tratamos dados técnicos limitados para segurança, prevenção de abuso e melhoria da confiabilidade, ponderando os direitos do usuário. Finalidades que dependem de consentimento não se apoiam apenas no legítimo interesse.

4.5 **Treinamento de modelos:** não treinamos modelos de inteligência artificial com o conteúdo do usuário sem um **opt-in separado e explícito**. A ausência de consentimento não impede o uso normal do produto.

4.6 **Não venderemos** dados pessoais nem os usaremos para publicidade comportamental de crianças e adolescentes.

## 5. Arquitetura local-first e dados no dispositivo

5.1 O Encre Agent é uma aplicação local-first: o motor nativo (Encre Agent Core), a biblioteca de agentes (Encre Agent Harness) e o aplicativo de desktop (Encre Agent Desktop) funcionam no dispositivo do usuário. Os dados listados na seção 3.6 não são transmitidos à Dunimd pelo simples uso local.

5.2 O usuário controla seus dados locais por meio das funções de exportação, backup e exclusão do aplicativo. A Dunimd não acessa esses dados, salvo se o usuário os enviar voluntariamente ao suporte ou ativar uma função na nuvem.

5.3 As **chaves de API** são cifradas em repouso com **AES-256-GCM**. O usuário é responsável por proteger o acesso físico e lógico ao seu dispositivo.

5.4 As 28 integrações de plataformas de chat, os 53 provedores de modelos e os 256 pacotes de complementos podem exigir conexões com serviços de terceiros; essas conexões se regem pelas políticas do terceiro correspondente.

## 6. Compartilhamento, operadores e terceiros

6.1 **Não vendemos** dados pessoais. Não os cedemos a anunciantes nem a corretores de dados.

6.2 **Operadores:** provedores de hospedagem, pagamento, suporte e segurança que tratam dados em nome da Dunimd sob contrato com obrigações de confidencialidade e segurança. Exigimos medidas equivalentes às descritas neste aviso.

6.3 **Provedores configurados pelo usuário:** quando o usuário conecta um provedor de IA, uma integração de chat ou um complemento de terceiros, o conteúdo é enviado **diretamente do dispositivo do usuário** ao provedor. A Dunimd não atua como intermediária nessa transferência e não recebe cópia do conteúdo. Aplicam-se os termos e avisos de privacidade do provedor.

6.4 **Exigências legais:** podemos divulgar dados quando exigido por autoridade competente mediante ordem ou requerimento válido conforme a lei brasileira, limitando-nos ao estritamente necessário e, quando lícito, notificando o usuário.

6.5 **Transferência de negócio:** em fusão, aquisição, reorganização ou venda de ativos, os dados poderão ser transferidos ao sucessor sob condições equivalentes e com aviso ao usuário, conforme a LGPD.

## 7. Transferências internacionais

7.1 **Modo local:** não há transferência internacional de dados do usuário, pois os dados permanecem em seu dispositivo.

7.2 **Transferências diretas do usuário:** se o usuário configurar um provedor localizado fora do Brasil, a transmissão ocorre diretamente entre seu dispositivo e o provedor, sob sua decisão e a política desse provedor.

7.3 **Transferências realizadas pela Dunimd:** quando utilizamos operadores ou serviços no exterior, o fazemos com base nos mecanismos do **art. 33 da LGPD**, como decisão de adequação da ANPD, cláusulas contratuais específicas, normas corporativas globais, consentimento do titular ou outra hipótese legal aplicável. Avaliamos a proteção de dados no país de destino.

7.4 O usuário pode solicitar informações sobre as transferências que o afetem escrevendo para dunimd@outlook.com com o assunto "Privacidade".

## 8. Retenção e exclusão

8.1 Retemos os dados apenas pelo tempo necessário às finalidades descritas e para cumprir obrigações legais, contábeis e fiscais.

| Categoria | Prazo orientativo |
|---|---|
| Dados de conta e faturamento | Duração da relação e até 5 anos após, conforme obrigações fiscais e civis |
| Dados de suporte | Até 3 anos após o encerramento do atendimento |
| Telemetria opcional | Até 12 meses, de forma agregada ou pseudonimizada |
| Metadados de inferência hospedada | Até 90 dias para operação e segurança |
| Registros de segurança | Até 12 meses, salvo exigência legal aplicável |

8.2 Ao fim dos prazos, os dados são eliminados ou anonimizados de forma irreversível.

8.3 O usuário pode solicitar a exclusão de seus dados conforme a seção 10. A exclusão local é feita no próprio aplicativo; a exclusão de dados na nuvem é atendida mediante solicitação.

8.4 Os backups são mantidos por no máximo 90 dias adicionais e eliminados de forma segura; não são usados para outras finalidades.

## 9. Segurança e resposta a incidentes

9.1 Aplicamos medidas administrativas, técnicas e físicas razoáveis, incluindo **TLS 1.2 ou superior** em trânsito, **AES-256-GCM** para chaves de API em repouso, acesso com privilégios mínimos, registro de auditoria e controles de acesso.

9.2 Vulnerabilidades podem ser reportadas conforme nosso [aviso de segurança](../../../SECURITY.md). Agradecemos a divulgação responsável e não tomaremos represálias contra pesquisadores de boa-fé.

9.3 Em caso de incidente de segurança relevante, comunicaremos **à ANPD e aos titulares afetados** conforme as regras da ANPD, em prazo compatível com a legislação e, quando aplicável, **em até 3 dias úteis**, descrevendo a natureza do incidente, os dados afetados, as medidas adotadas e as recomendações de proteção.

9.4 Se o incidente afetar apenas dados armazenados no dispositivo do usuário, cabe a ele manter seu equipamento atualizado; informaremos sobre atualizações de segurança relevantes.

## 10. Seus direitos e como exercê-los

10.1 O usuário pode exercer os direitos do **art. 18 da LGPD**: confirmação da existência de tratamento, acesso, correção, anonimização, bloqueio ou eliminação de dados desnecessários, excessivos ou tratados em desconformidade, portabilidade, eliminação de dados tratados com consentimento, informação sobre compartilhamento, informação sobre a possibilidade de não fornecer consentimento e suas consequências, e revogação do consentimento.

10.2 **Procedimento:** envie uma solicitação para **dunimd@outlook.com** com o assunto "Privacidade", informando nome, meio de contato, direito pretendido e os dados que permitam identificar a conta. Podemos solicitar informações adicionais para verificar sua identidade, sem coletar mais do que o necessário.

10.3 **Prazo de resposta:** responderemos em até **15 dias** contados do recebimento da solicitação, conforme o art. 19 da LGPD, prorrogável por justificativa fundamentada.

10.4 Se a solicitação proceder, a faremos efetiva nos prazos legais aplicáveis. Você pode revogar o consentimento para finalidades secundárias a qualquer momento, sem que o Serviço lhe seja negado.

10.5 **Reclamações:** se não estiver satisfeito com a resposta, você pode reclamar à **ANPD** ou, em matéria de consumo, aos órgãos de defesa do consumidor, como o **Procon** e a **Senacon**. Pedimos que tente primeiro a solução direta conosco.

10.6 Não tomamos decisões automatizadas que produzam efeitos jurídicos significativos sobre o usuário sem intervenção humana, salvo se o usuário solicitar ou a lei permitir com garantias. O usuário pode solicitar revisão humana de decisões automatizadas.

## 11. Divulgações específicas sobre inteligência artificial

11.1 **Sem treinamento sem consentimento:** não usamos prompts, respostas, histórico nem conteúdo do usuário para treinar modelos sem um opt-in separado e explícito.

11.2 **Saídas probabilísticas:** as respostas de IA podem ser imprecisas, incompletas ou desatualizadas. O usuário deve verificá-las antes de usá-las em decisões profissionais, jurídicas, médicas, financeiras ou de segurança.

11.3 **Revisão humana:** as saídas de IA não substituem o julgamento humano nem assessoria profissional. Em contextos regulados, o usuário deve manter supervisão humana.

11.4 **Transparência:** procuramos que as funções de IA identifiquem quando um conteúdo é gerado ou assistido por IA e oferecemos controles para desativar funções.

11.5 **Mídia sintética:** o usuário deve rotular imagens, áudio ou vídeo gerados ou alterados por IA quando seu uso puder induzir a erro, e não deve se passar por pessoas reais.

11.6 **Decisões automatizadas:** não perfilamos nem tomamos decisões automatizadas com efeitos significativos sobre o usuário com base em dados sensíveis.

## 12. Privacidade de crianças e adolescentes

12.1 Os Serviços **não são direcionados a menores de 18 anos**. No Brasil, a maioridade é 18 anos. Não coletamos deliberadamente dados de crianças e adolescentes sem o consentimento de pelo menos um dos pais ou do responsável legal.

12.2 Conforme o art. 14 da LGPD e o ECA: para **crianças (menores de 12 anos)**, o tratamento exige consentimento específico e em destaque de pelo menos um dos pais ou responsável legal; para **adolescentes (de 12 a 18 anos)**, o tratamento deve ser compatível com o melhor interesse e, quando aplicável, com a assistência do responsável legal. Consulte a [Privacidade de Crianças e Adolescentes](MINORS_PRIVACY.md).

12.3 Não realizamos publicidade comportamental nem perfilamento comercial de crianças e adolescentes. Se detectarmos uma conta de menor sem consentimento aplicável, a suspenderemos ou eliminaremos seus dados conforme a lei.

## 13. Alterações, reclamações e contato

13.1 Podemos atualizar este aviso. Alterações relevantes serão notificadas com pelo menos **30 dias** de antecedência por aviso no aplicativo ou por e-mail, quando o usuário tiver fornecido um. O uso continuado após a entrada em vigor implica aceitação, sem prejuízo dos direitos reconhecidos por lei.

13.2 **Contato:** dunimd@outlook.com (assunto "Privacidade") · https://dunimd.com.

13.3 **Idioma:** a versão em português prevalece para usuários no Brasil. As traduções são informativas.

13.4 Este aviso não constitui assessoria jurídica. Em caso de dúvida, prevalecem a LGPD e demais leis brasileiras obrigatórias.

---

*Este documento integra o [Contrato do Usuário](USER_AGREEMENT.md) e deve ser lido em conjunto com ele; não constitui assessoria jurídica. A legislação local obrigatória prevalece sobre qualquer disposição deste aviso.*
