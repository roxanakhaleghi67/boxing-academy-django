from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from .models import Category, Product, Order, OrderItem


def product_list(request):
    q = request.GET.get("q", "").strip()
    cat = request.GET.get("cat", "")
    qs = Product.objects.select_related("category")
    if q:
        qs = qs.filter(name__icontains=q)
    if cat:
        qs = qs.filter(category__slug=cat)
    return render(request, "pages/shop.html", {
        "products": qs, "categories": Category.objects.all(), "q": q, "cat": cat,
    })


def product_detail(request, slug):
    from config.seo import product_seo
    product = get_object_or_404(Product, slug=slug)
    return render(request, "pages/product.html", {
        "product": product,
        "related": Product.objects.exclude(pk=product.pk)[:4],
        "page_seo": product_seo(request, product),
    })


def add_to_cart(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    cart = request.session.get("cart", {})
    cart[str(product.id)] = cart.get(str(product.id), 0) + 1
    request.session["cart"] = cart
    messages.success(request, f"«{product.name}» به سبد اضافه شد.")
    return redirect(request.META.get("HTTP_REFERER") or "shop")


def remove_from_cart(request, product_id):
    cart = request.session.get("cart", {})
    cart.pop(str(product_id), None)
    request.session["cart"] = cart
    return redirect("cart")


def _cart_items(request):
    cart = request.session.get("cart", {})
    items, total = [], 0
    for pid, qty in cart.items():
        product = Product.objects.filter(pk=pid).first()
        if not product:
            continue
        line = product.price * qty
        total += line
        items.append({"product": product, "qty": qty, "line": line})
    return items, total


def cart_view(request):
    items, total = _cart_items(request)
    return render(request, "pages/cart.html", {"items": items, "total": total})


def checkout(request):
    items, total = _cart_items(request)
    if not items:
        return redirect("shop")
    if request.method == "POST":
        order = Order.objects.create(
            user=request.user if request.user.is_authenticated else None,
            full_name=request.POST.get("full_name", ""),
            phone=request.POST.get("phone", ""),
            note=request.POST.get("note", ""),
            total=total,
            status=Order.Status.PAID,
        )
        for it in items:
            OrderItem.objects.create(order=order, product=it["product"], name=it["product"].name,
                                     qty=it["qty"], price=it["product"].price)
        request.session["cart"] = {}
        messages.success(request, f"سفارش #{order.pk} ثبت شد (نمایشی، بدون کسر وجه).")
        return redirect("shop")
    return render(request, "pages/checkout.html", {"items": items, "total": total})
