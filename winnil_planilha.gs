// Planilha Win To Nil 1º tempo (29/11/2026). Fica no Apps Script da própria planilha (Extensões > Apps Script).
// Puxa a cada 1 min o arquivo que o servidor da Cúpula monta (21h e 25 min antes de cada jogo) e reescreve a aba.
// A "Odd Builder" digitada é guardada pelo nome do jogo, então nada se perde quando a lista muda.
// Instalar: cole tudo, salve, escolha a função "instalar" e clique em Executar (autorize uma vez). Pronto.

var URL_DADOS = 'https://150-230-229-46.sslip.io/winnil/dados.json';
var CAB = ['Hora', 'Jogo', 'Zebra (não marca)', 'Liga', 'Fair', 'Atualizada', 'Odd Builder', '1/4 Kelly', 'Pinnacle'];
var LARG = [70, 255, 330, 220, 75, 95, 105, 95, 75];
var OB = 7;  // coluna da Odd Builder

function instalar() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('atualizar').timeBased().everyMinutes(1).create();
  PropertiesService.getScriptProperties().deleteProperty('versao');
  atualizar();
}

function atualizar() {
  var r = UrlFetchApp.fetch(URL_DADOS + '?t=' + Date.now(), { muteHttpExceptions: true });
  if (r.getResponseCode() !== 200) return;
  var d = JSON.parse(r.getContentText());
  var props = PropertiesService.getScriptProperties();
  if (props.getProperty('versao') === d.versao) return;

  var lock = LockService.getScriptLock();
  if (!lock.tryLock(30000)) return;
  try {
    var sh = SpreadsheetApp.getActive().getSheets()[0];
    var ult = sh.getLastRow();
    var guardadas = {};  // jogo -> Odd Builder digitada
    var cores = {};      // jogo -> cores da linha que a pessoa pintou (30/11: as linhas pintadas de verde sumiam)
    var PADRAO = { '#ffffff': 1, '#fff9c4': 1, '#f3f3f3': 1 };
    if (ult > 1) {
      var fundos = sh.getRange(2, 1, ult - 1, CAB.length).getBackgrounds();
      sh.getRange(2, 1, ult - 1, OB).getValues().forEach(function (l, k) {
        if (l[1] && l[OB - 1] !== '') guardadas[l[1]] = l[OB - 1];
        if (l[1] && fundos[k].some(function (c) { return !PADRAO[String(c).toLowerCase()]; })) cores[l[1]] = fundos[k];
      });
    }
    var jogos = d.jogos || [];
    var n = jogos.length;

    var cab = (d.cabecalho && d.cabecalho.length === CAB.length) ? d.cabecalho : CAB;  // o servidor manda o nome das colunas
    sh.getRange(1, 1, 1, CAB.length).setValues([cab]);
    if (ult > 1) sh.getRange(2, 1, ult - 1, CAB.length).clearContent();
    if (n) {
      sh.getRange(2, 1, n, 1).setNumberFormat('@');  // "15:00" e "29/11 23:00" ficam texto
      sh.getRange(2, 6, n, 1).setNumberFormat('@');
      sh.getRange(2, 1, n, 6).setValues(jogos.map(function (j) {
        return [j.hora, j.jogo, j.favorito, j.liga, j.fair === null ? '' : j.fair, j.fair_em || ''];
      }));
      sh.getRange(2, OB, n, 1).setValues(jogos.map(function (j) {
        return [guardadas[j.jogo] !== undefined ? guardadas[j.jogo] : ''];
      }));
      sh.getRange(2, 9, n, 1).setRichTextValues(jogos.map(function (j) {
        return [SpreadsheetApp.newRichTextValue().setText('abrir').setLinkUrl(j.link).build()];
      }));
      // 1/4 de Kelly com a fair: (odd/fair - 1)/(odd - 1)/4; 0% sem valor. Planilha em português usa ";".
      var kelly = sh.getRange(2, 8, n, 1);
      var ok = true;
      try {
        kelly.setFormulaR1C1('=IF(OR(RC[-1]="",RC[-3]=""),"",MAX(0,(RC[-1]/RC[-3]-1)/(RC[-1]-1))/4)');
        SpreadsheetApp.flush();
        ok = String(sh.getRange(2, 8).getDisplayValue()).indexOf('#') !== 0;
      } catch (e) { ok = false; }
      if (!ok) {
        kelly.setFormulaR1C1('=IF(OR(RC[-1]="";RC[-3]="");"";MAX(0;(RC[-1]/RC[-3]-1)/(RC[-1]-1))/4)');
      }
    }
    visual(sh, Math.max(n, 1));
    jogos.forEach(function (j, k) {  // devolve as cores pintadas, cada uma no seu jogo
      if (cores[j.jogo]) sh.getRange(k + 2, 1, 1, CAB.length).setBackgrounds([cores[j.jogo]]);
    });
    props.setProperty('versao', d.versao);
  } finally {
    lock.releaseLock();
  }
}

function visual(sh, n) {
  var tot = n + 1;
  if (sh.getMaxRows() > tot + 30) sh.deleteRows(tot + 31, sh.getMaxRows() - tot - 30);
  if (sh.getMaxColumns() > CAB.length) sh.deleteColumns(CAB.length + 1, sh.getMaxColumns() - CAB.length);
  var linhas = sh.getMaxRows();
  sh.setFrozenRows(1);
  for (var c = 0; c < LARG.length; c++) sh.setColumnWidth(c + 1, LARG[c]);
  sh.setRowHeight(1, 32);
  var tudo = sh.getRange(1, 1, linhas, CAB.length);
  tudo.setFontFamily('Arial').setFontSize(10).setVerticalAlignment('middle').setFontWeight('normal')
      .setFontColor('#000000').setBackground(null).setBorder(false, false, false, false, false, false);
  var cab = sh.getRange(1, 1, 1, CAB.length);
  cab.setBackground('#a6a6a6').setFontColor('#ffffff').setFontWeight('bold').setHorizontalAlignment('center');
  sh.getRange(2, 1, linhas - 1, CAB.length).setHorizontalAlignment('left');
  sh.getRange(2, 1, linhas - 1, 1).setHorizontalAlignment('center').setFontWeight('bold');
  sh.getRange(2, 3, linhas - 1, 1).setFontWeight('bold');
  sh.getRange(2, 4, linhas - 1, 1).setFontColor('#808080');
  sh.getRange(2, 5, linhas - 1, 1).setNumberFormat('0.000').setHorizontalAlignment('right');
  sh.getRange(2, 6, linhas - 1, 1).setHorizontalAlignment('center').setFontColor('#808080').setWrapStrategy(SpreadsheetApp.WrapStrategy.CLIP);
  sh.getRange(2, 7, linhas - 1, 1).setNumberFormat('0.00').setHorizontalAlignment('center');
  sh.getRange(2, 8, linhas - 1, 1).setNumberFormat('0.00%').setHorizontalAlignment('center').setFontWeight('bold');
  sh.getRange(2, 9, linhas - 1, 1).setHorizontalAlignment('center');
  // linhas alternadas (branco / cinza claro) e a coluna da Odd Builder em amarelo
  sh.getBandings().forEach(function (b) { b.remove(); });
  sh.getRange(2, 1, tot - 1, CAB.length).applyRowBanding(SpreadsheetApp.BandingTheme.LIGHT_GREY, false, false)
    .setFirstRowColor('#ffffff').setSecondRowColor('#f3f3f3');
  sh.getRange(2, OB, linhas - 1, 1).setBackground('#fff9c4');
  sh.getRange(1, 1, tot, CAB.length).setBorder(true, true, true, true, true, true, '#d9d9d9', SpreadsheetApp.BorderStyle.SOLID);
}
