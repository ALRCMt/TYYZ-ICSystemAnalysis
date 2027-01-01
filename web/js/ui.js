/* 界面小交互：顶部折叠运行日志 */
(function(){
  const $ = (s) => document.querySelector(s);
  const logToggle = $("#logToggle");
  const logPanel = $("#logPanel");
  const logEl = $("#log");

  function setLog(open){
    if(!logPanel || !logToggle) return;
    logPanel.hidden = !open;
    logToggle.setAttribute("aria-expanded", String(open));
    const txt = logToggle.querySelector(".expand-text");
    if(txt) txt.textContent = open ? "收起" : "展开";
    if(open && logEl) logEl.scrollTop = logEl.scrollHeight;
  }

  if(logToggle && logPanel){
    logToggle.addEventListener("click", () => setLog(logPanel.hidden));
    document.addEventListener("keydown", (e) => {
      if(e.key === "Escape" && !logPanel.hidden) setLog(false);
    });
    document.addEventListener("click", (e) => {
      if(!logPanel.hidden && !e.target.closest(".logdock")) setLog(false);
    });
  }
})();
