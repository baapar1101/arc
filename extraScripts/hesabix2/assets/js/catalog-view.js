(function () {
  var root = document.getElementById("hx-catalog");
  var stage = document.querySelector(".hx-catalog-stage");
  var printBtn = document.querySelector("[data-catalog-print]");
  if (!root || !stage) {
    return;
  }

  var fitBox = document.createElement("div");
  fitBox.className = "hx-catalog-fit";
  root.parentNode.insertBefore(fitBox, root);
  fitBox.appendChild(root);

  function resetScale() {
    root.style.zoom = "";
    root.style.transform = "";
    root.style.transformOrigin = "";
    root.style.width = "";
    root.style.marginLeft = "";
    root.style.direction = "";
    fitBox.style.width = "";
    fitBox.style.height = "";
    fitBox.style.margin = "";
    fitBox.style.overflow = "";
    fitBox.style.direction = "";
    stage.style.height = "";
    stage.style.direction = "";
  }

  function fit() {
    resetScale();
    if (window.matchMedia("print").matches) {
      return;
    }
    var page = root.querySelector(".page");
    if (!page) {
      return;
    }
    var pageWidth = page.offsetWidth;
    var avail = Math.max(280, document.documentElement.clientWidth - 16);
    var scale = Math.min(1, avail / pageWidth);
    if (scale >= 0.999) {
      return;
    }
    fitBox.style.direction = "ltr";
    fitBox.style.width = pageWidth * scale + "px";
    fitBox.style.height = Math.ceil(root.scrollHeight * scale) + "px";
    fitBox.style.margin = "0 auto";
    fitBox.style.overflow = "hidden";
    root.style.direction = "rtl";
    root.style.width = pageWidth + "px";
    root.style.transformOrigin = "top left";
    root.style.transform = "scale(" + scale + ")";
  }

  if (printBtn) {
    printBtn.addEventListener("click", function () {
      window.print();
    });
  }

  window.addEventListener("resize", fit);
  window.addEventListener("beforeprint", resetScale);
  window.addEventListener("afterprint", fit);
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(fit);
  }
  fit();
})();
