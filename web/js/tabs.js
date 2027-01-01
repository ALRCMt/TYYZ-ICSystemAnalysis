/* 页签切换 + 滑动指示条 */
(function(){
  const tabs = Array.from(document.querySelectorAll(".tab"));
  const ink = document.querySelector(".tab-ink");
  const viewReader = document.getElementById("tab-reader");
  const viewEdit = document.getElementById("tab-edit");

  function moveInk(tab){
    if(!ink || !tab) return;
    ink.style.transform = "translateX(" + tab.offsetLeft + "px)";
    ink.style.width = tab.offsetWidth + "px";
  }

  function activate(tab){
    tabs.forEach(t => {
      const on = t === tab;
      t.classList.toggle("is-active", on);
      t.setAttribute("aria-selected", String(on));
    });
    const id = tab.dataset.tab;
    if(viewReader) viewReader.classList.toggle("hidden", id !== "reader");
    if(viewEdit) viewEdit.classList.toggle("hidden", id !== "edit");
    moveInk(tab);
  }

  tabs.forEach(t => t.addEventListener("click", () => activate(t)));
  window.addEventListener("resize", () => moveInk(document.querySelector(".tab.is-active")));
  requestAnimationFrame(() => moveInk(document.querySelector(".tab.is-active")));
})();
