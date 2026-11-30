// Planilha Win To Nil 1º tempo (29/11/2026). Fica no Apps Script da própria planilha (Extensões > Apps Script).
// Puxa a cada 5 min o arquivo que o servidor da Cúpula monta (21h e 25 min antes de cada jogo) e reescreve a aba.
// A "Odd Builder" digitada é guardada pelo nome do jogo, então nada se perde quando a lista muda.
// Instalar: cole tudo, salve, escolha a função "instalar" e clique em Executar (autorize uma vez). Pronto.

var URL_DADOS = 'https://150-230-229-46.sslip.io/winnil/dados.json';
var CAB = ['Data/Hora', 'Jogo', 'Favorito', 'Odd Pinnacle', 'Fair', 'Fair atualizada', 'Link', 'Odd Builder', 'Stake (¼ Kelly)'];
var LARG = [110, 300, 190, 110, 90, 130, 80, 110, 130];

function instalar() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('atualizar').timeBased().everyMinutes(5).create();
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
    if (ult > 1) {
      sh.getRange(2, 1, ult - 1, 8).getValues().forEach(function (l) {
        if (l[1] && l[7] !== '') guardadas[l[1]] = l[7];
      });
    }
    var jogos = d.jogos || [];
    var n = jogos.length;
    var vals = jogos.map(function (j) {
      return [j.data_hora, j.jogo, j.favorito, j.odd, j.fair, j.fair_em,
              j.link, guardadas[j.jogo] !== undefined ? guardadas[j.jogo] : ''];
    });

    sh.getRange(1, 1, 1, CAB.length).setValues([CAB]);
    if (ult > 1) sh.getRange(2, 1, ult - 1, CAB.length).clearContent();
    if (n) {
      sh.getRange(2, 1, n, 1).setNumberFormat('@');  // "30/11 15:00" fica texto (senão vira data)
      sh.getRange(2, 6, n, 1).setNumberFormat('@');
      sh.getRange(2, 1, n, 6).setValues(vals.map(function (v) { return v.slice(0, 6); }));
      sh.getRange(2, 7, n, 1).setRichTextValues(vals.map(function (v) {
        return [SpreadsheetApp.newRichTextValue().setText('Abrir').setLinkUrl(v[6]).build()];
      }));
      sh.getRange(2, 8, n, 1).setValues(vals.map(function (v) { return [v[7]]; }));
      // Stake = 1/4 de Kelly com a fair: (odd/fair - 1)/(odd - 1)/4; 0% sem valor. Planilha em português usa ";".
      var kelly = sh.getRange(2, 9, n, 1);
      var ok = true;
      try {
        kelly.setFormulaR1C1('=IF(RC[-1]="","",MAX(0,(RC[-1]/RC[-4]-1)/(RC[-1]-1))/4)');
        SpreadsheetApp.flush();
        ok = String(sh.getRange(2, 9).getDisplayValue()).indexOf('#') !== 0;
      } catch (e) { ok = false; }
      if (!ok) {
        kelly.setFormulaR1C1('=IF(RC[-1]="";"";MAX(0;(RC[-1]/RC[-4]-1)/(RC[-1]-1))/4)');
      }
    }
    visual(sh, Math.max(n, 1));
    props.setProperty('versao', d.versao);
  } finally {
    lock.releaseLock();
  }
}

function visual(sh, n) {
  var tot = Math.max(n + 1, 2);
  if (sh.getMaxRows() > tot + 50) sh.deleteRows(tot + 51, sh.getMaxRows() - tot - 50);
  if (sh.getMaxColumns() > CAB.length) sh.deleteColumns(CAB.length + 1, sh.getMaxColumns() - CAB.length);
  sh.setFrozenRows(1);
  for (var c = 0; c < LARG.length; c++) sh.setColumnWidth(c + 1, LARG[c]);
  var cab = sh.getRange(1, 1, 1, CAB.length);
  cab.setFontWeight('bold').setBackground('#f1f3f4').setFontColor('#202124');
  var tudo = sh.getRange(1, 1, sh.getMaxRows(), CAB.length);
  tudo.setFontFamily('Arial').setFontSize(10).setVerticalAlignment('middle').setHorizontalAlignment('center');
  sh.getRange(2, 2, sh.getMaxRows() - 1, 2).setHorizontalAlignment('left');
  sh.getRange(2, 1, sh.getMaxRows() - 1, 1).setNumberFormat('@');
  sh.getRange(2, 4, sh.getMaxRows() - 1, 2).setNumberFormat('0.000');
  sh.getRange(2, 6, sh.getMaxRows() - 1, 1).setNumberFormat('@').setFontColor('#80868b');
  sh.getRange(2, 8, sh.getMaxRows() - 1, 1).setNumberFormat('0.00');
  sh.getRange(1, 8, sh.getMaxRows(), 1).setBackground('#fff2cc');
  sh.getRange(1, 8).setBackground('#ffd966');
  sh.getRange(2, 9, sh.getMaxRows() - 1, 1).setNumberFormat('0.00%').setFontWeight('bold');
  sh.getRange(1, 1, tot, CAB.length).setBorder(true, true, true, true, true, true, '#e0e0e0', SpreadsheetApp.BorderStyle.SOLID);
}
