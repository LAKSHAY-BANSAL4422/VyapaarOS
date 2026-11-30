from decimal import Decimal
from uuid import uuid4
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.test import TestCase
from rest_framework.test import APIClient
from .commerce_models import Contact, Entry, Membership, Product
from .models import Business, BusinessSetup


class CommerceTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("trader")
        self.api = APIClient()
        self.api.force_authenticate(self.owner)
        self.business = Business.objects.create(owner=self.owner,name="Example Store",state="Goa")
        BusinessSetup.objects.create(business=self.business,owner_name="Owner",currency="INR",gst_registered=False,
                                     fiscal_start_month=4,opening_cash=1000,opening_bank=50)
        self.root = f"/api/books/{self.business.pk}/"
        self.product = Product.objects.create(business=self.business,sku="A",name="Tea")
        self.customer = Contact.objects.create(business=self.business,kind="customer",name="Test customer")

    def transaction(self, kind, **fields):
        return self.api.post(self.root+"transactions/",{"kind":kind,"request_id":str(uuid4()),**fields},format="json")

    def line(self, qty, price):
        return {"product":self.product.pk,"quantity":qty,"unit_price":price}

    def test_batched_sale_return_with_partial_payment_rounding_and_retry(self):
        self.business.setup.gst_registered=True
        self.business.setup.save()
        purchase={**self.line("3","2"),"batch_code":"B1","expiry":"2099-01-01"}
        self.assertEqual(self.transaction("purchase",lines=[purchase]).status_code,200)
        sale={**self.line("3","10"),"batch_code":"B1","gst_rate":"18","inclusive":True,"discount":"0.01"}
        invoice=self.transaction("sale",lines=[sale],contact=self.customer.pk,settlement="credit",tax_treatment="intrastate").data["id"]
        self.transaction("receipt",reference=invoice,amount="20")
        path=self.root+f"documents/{invoice}/"
        line=self.api.get(path).data["lines"][0]
        self.assertEqual((line["batch__code"],line["available"]),("B1","3.000"))
        draft={"request_id":str(uuid4()),"reason":"Customer return","refund_account":"bank","lines":[{"line":line["id"],"quantity":"1"}]}
        def send(data, preview=False):
            return self.api.post(path+"returns/"+("?preview=1" if preview else ""),data,format="json")
        quote=send(draft,True)
        self.assertEqual(quote.data,{"total":"9.99","credit":"9.99","refund":"0.00"})
        self.assertEqual(self.product.batches.get().quantity,0)
        self.transaction("receipt",reference=invoice,amount="1")
        self.assertEqual(send({**draft,"expected_credit":"9.99","expected_total":"9.99"}).status_code,400)
        quote=send(draft,True).data
        self.assertEqual(quote["credit"],"8.99")
        first={**draft,"expected_credit":quote["credit"],"expected_total":quote["total"]}
        note=send(first)
        self.assertEqual(note.status_code,200,note.data)
        self.assertEqual(send(first).data,note.data)
        self.assertEqual(self.api.get(self.root+f"documents/{note.data['id']}/").data["settlement_parts"],
                         {"receivables":"8.99","bank":"1.00"})
        self.assertEqual(self.api.get(path).data["lines"][0]["available"],"2.000")
        last={**draft,"request_id":str(uuid4()),"lines":[{"line":line["id"],"quantity":"2"}]}
        last_quote=send(last,True).data
        self.assertEqual(last_quote,{"total":"20.00","credit":"0.00","refund":"20.00"})
        self.assertEqual(send({**last,"expected_credit":"0","expected_total":"20"}).status_code,200)
        self.assertEqual(send({**draft,"request_id":str(uuid4())},True).status_code,400)
        self.assertEqual(self.product.batches.get().quantity,3)
        report=self.api.get(self.root+"reports/").json()
        self.assertEqual((report["profit"],report["output"],report["posting_difference"]),("0.00","0.00","0.00"))
        self.assertFalse(self.api.get(path).data["can_return"])
        self.assertEqual(self.api.get(self.root+"outstanding/?kind=receipt").data["rows"],[])

    def test_batches_expiry_unassigned_and_reversed_multi_batch_lines(self):
        from datetime import timedelta
        today=timezone.localdate()
        def lot(code,qty,expiry):
            return {**self.line(qty,"2"),"batch_code":code,"expiry":str(expiry)}
        expired=lot("OLD","2",today-timedelta(days=1))
        usable=lot("NEW","3",today+timedelta(days=10))
        purchase=self.transaction("purchase",lines=[expired,usable,self.line("1","2")])
        self.assertEqual(purchase.status_code,200,purchase.data)
        self.assertEqual(self.transaction("sale",lines=[self.line("2","4")]).status_code,400)
        self.assertEqual(self.transaction("sale",lines=[{**self.line("1","4"),"batch_code":"OLD"}]).status_code,400)
        self.assertEqual(self.transaction("purchase",lines=[{**expired,"expiry":str(today)}]).status_code,400)
        voice=self.api.post(self.root+"voice-draft/",{"text":"sell 4 A at 10"},format="json").data["proposal"]
        self.assertEqual([r.get("batch_code") for r in voice["lines"]],["NEW",None])
        self.assertIn("clarification",self.api.post(self.root+"voice-draft/",{"text":"sell 5 A at 10"},format="json").data)
        self.api.post(self.root+"alerts/",{"action":"refresh"},format="json")
        alerts=self.api.get(self.root+"alerts/").data["rows"]
        self.assertEqual(sum(a["category"]=="Batch expiry" for a in alerts),2)
        path=self.root+f"products/{self.product.pk}/history/"
        self.assertEqual([r["change"] for r in self.api.get(path).data["rows"]],["6.000"])
        self.api.post(self.root+f"documents/{purchase.data['id']}/reverse/",{"reason":"Correction"},format="json")
        self.product.refresh_from_db()
        self.assertEqual((self.product.quantity,self.product.stock_value),(0,0))
        self.assertFalse(self.product.batches.exclude(quantity=0).exists())

    def test_supplier_return_at_average_cost_and_cross_tenant_access(self):
        supplier=Contact.objects.create(business=self.business,kind="supplier",name="Vendor")
        original=self.transaction("purchase",lines=[self.line("2","10")],settlement="credit",contact=supplier.pk).data["id"]
        self.transaction("purchase",lines=[self.line("2","30")])
        doc=self.root+f"documents/{original}/"
        row=self.api.get(doc).data["lines"][0]
        draft={"request_id":str(uuid4()),"reason":"Supplier accepted return","refund_account":"cash",
               "lines":[{"line":row["id"],"quantity":"2"}],"expected_credit":"20","expected_total":"20"}
        note=self.api.post(doc+"returns/",draft,format="json")
        self.assertEqual(note.status_code,200,note.data)
        self.product.refresh_from_db()
        self.assertEqual((self.product.quantity,self.product.stock_value),(2,40))
        self.assertEqual(self.api.get(self.root+"reports/").data["profit"],"-20.00")
        undo=self.api.post(self.root+f"documents/{note.data['id']}/reverse/",{"reason":"Correction"},format="json")
        self.assertEqual(undo.status_code,200)
        self.assertEqual(self.api.get(doc).data["lines"][0]["available"],"2.000")
        self.assertEqual(self.api.get(self.root+"outstanding/?kind=payment").data["rows"][0]["due"],"20.00")
        other=get_user_model().objects.create_user("other-return-user")
        self.api.force_authenticate(other)
        self.assertEqual(self.api.post(doc+"returns/",draft,format="json").status_code,404)
        Membership.objects.create(user=other,business=self.business,role="cashier")
        self.assertEqual(self.api.post(doc+"returns/",draft,format="json").status_code,403)

    def test_stock_credit_sale_and_partial_receipt(self):
        bought = self.transaction("purchase",lines=[self.line("10","4.25")])
        self.assertEqual(bought.status_code,200,bought.data)
        key = str(uuid4())
        sale = {"kind":"sale","request_id":key,"settlement":"credit","contact":self.customer.pk,
                "lines":[self.line("2","9.30")]}
        preview = self.api.post(self.root+"transactions/?preview=1",sale,format="json")
        self.assertEqual(preview.data["total"],"18.60")
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity,10)
        sold = self.api.post(self.root+"transactions/",sale,format="json")
        self.assertEqual(sold.data,self.api.post(self.root+"transactions/",sale,format="json").data)
        self.assertEqual(self.transaction("receipt",reference=sold.data["id"],amount="5.25").status_code,200)
        self.assertEqual(self.transaction("receipt",reference=sold.data["id"],amount="15").status_code,400)
        records=self.api.get(self.root).json()
        self.assertEqual(records["balances"]["receivables"],"13.35")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_value,Decimal("34.00"))
        for entry in Entry.objects.all():
            self.assertEqual(entry.postings.aggregate(n=Sum("amount"))["n"],0)
        self.assertEqual(self.transaction("sale",lines=[self.line("11","5")]).status_code,400)
        self.assertEqual(Entry.objects.count(),4)

    def test_permissions_and_foreign_catalogue(self):
        outsider=get_user_model().objects.create_user("employee")
        foreign=Business.objects.create(owner=outsider,name="Another store")
        product=Product.objects.create(business=foreign,name="Foreign",sku="B")
        self.assertEqual(self.transaction("purchase",lines=[{"product":product.pk,"quantity":1,"unit_price":2}]).status_code,404)
        self.assertFalse(Entry.objects.exists())
        self.api.force_authenticate(outsider)
        self.assertEqual(self.api.get(self.root).status_code,404)
        Membership.objects.create(user=outsider,business=self.business,role="cashier")
        self.assertEqual(self.api.get(self.root).status_code,200)
        self.assertEqual(self.transaction("expense",amount=4,memo="test").status_code,403)
        self.assertEqual(self.api.get(self.root+"members/").status_code,403)

    def test_discount_tax_and_reversed_movement_history(self):
        setup = self.business.setup
        setup.gst_registered = True
        setup.save()
        self.transaction("purchase", lines=[self.line("10", "5")])
        sale = self.transaction("sale", tax_treatment="intrastate", lines=[
            {**self.line("2","59"), "gst_rate":"18", "inclusive":True, "discount":"11.80"}])
        self.assertEqual(sale.data["total"], "106.20")
        doc = self.api.get(self.root+f"documents/{sale.data['id']}/").data
        self.assertEqual(doc["lines"][0]["subtotal"], "90.00")
        self.assertEqual(doc["lines"][0]["gst_amount"], "16.20")
        self.assertEqual(self.api.get(self.root+"reports/").json()["posting_difference"], "0.00")
        self.assertEqual(self.transaction("sale", lines=[{**self.line("1","5"),"discount":"6"}]).status_code, 400)
        undo = self.api.post(self.root+f"documents/{sale.data['id']}/reverse/", {"reason":"Cancelled"}, format="json")
        self.assertEqual(undo.status_code, 200)
        moves = self.api.get(self.root+f"products/{self.product.pk}/history/").data["rows"]
        self.assertEqual([m["change"] for m in moves], ["2.000","-2.000","10.000"])
        self.assertEqual(self.api.get(self.root+"reports/").json()["recalculated"], "0.00")

    def test_invoice_snapshot_year_rollover_and_retry(self):
        setup = self.business.setup
        setup.address = "10 Old Road"
        setup.save()
        contact_path = self.root+f"contacts/{self.customer.pk}/"
        self.assertEqual(self.api.patch(contact_path, {"address":"24 Market Road"}, format="json").status_code, 200)
        self.transaction("purchase", date="2020-03-31", lines=[self.line("6","4")])
        def sale(day, **fields):
            return self.transaction("sale", date=day, contact=self.customer.pk, lines=[self.line("1","10")], **fields)
        first = sale("2020-03-31")
        request_id = str(uuid4())
        april = sale("2020-04-01", request_id=request_id)
        self.assertEqual(april.data, sale("2020-04-01", request_id=request_id).data)
        next_april = sale("2020-04-01")
        self.assertEqual(list(Entry.objects.filter(kind="sale").order_by("pk").values_list("invoice_number",flat=True)),
                         ["INV/2019/000001","INV/2020/000001","INV/2020/000002"])
        self.assertNotEqual(april.data["id"], next_april.data["id"])
        setup.address="New location"
        setup.save()
        self.api.patch(contact_path, {"name":"New business name","address":"New address"}, format="json")
        doc=self.api.get(self.root+f"documents/{first.data['id']}/").data
        self.assertEqual((doc["seller_address"],doc["buyer_address"],doc["contact"]),
                         ("10 Old Road","24 Market Road","Test customer"))

    def test_outstanding_invoice_search_receipt_and_reversal(self):
        self.transaction("purchase", lines=[self.line("10","3")])
        sale=self.transaction("sale",settlement="credit",contact=self.customer.pk,lines=[self.line("2","10")])
        original=sale.data["id"]
        serial=Entry.objects.get(pk=original).invoice_number
        path=self.root+"outstanding/"
        def rows(query):
            return self.api.get(path,{"kind":"receipt","q":query}).json()["rows"]
        def reverse(entry):
            return self.api.post(self.root+f"documents/{entry}/reverse/",{"reason":"Correction"},format="json")
        receipt=self.transaction("receipt", reference=original, amount="8")
        expected=[{"id":original,"number":serial,"name":"Test customer","due":"12.00"}]
        for query in [serial,"customer",f"#{original}",""]:
            self.assertEqual(rows(query), expected)
        self.assertEqual(self.api.get(path,{"kind":"receipt","before":original}).json()["rows"],[])
        paid=self.transaction("receipt", reference=original, amount="12")
        self.assertEqual(rows(serial),[])
        reverse(paid.data["id"])
        self.assertEqual(rows(serial),expected)
        reverse(receipt.data["id"])
        reverse(original)
        self.assertEqual(rows(serial),[])
        restricted=get_user_model().objects.create_user("restricted")
        self.api.force_authenticate(restricted)
        self.assertEqual(self.api.get(path,{"kind":"receipt"}).status_code,404)
        Membership.objects.create(user=restricted,business=self.business,role="cashier")
        self.assertEqual(self.api.get(path,{"kind":"payment"}).status_code,403)

    def test_catalogue_barcode_permissions_and_uniqueness(self):
        path = self.root+f"products/{self.product.pk}/"
        update = {"category":"Groceries","barcode":"00001234"}
        self.assertEqual(self.api.patch(path, update, format="json").status_code, 200)
        create = self.root+"catalogue/products/"
        self.assertEqual(self.api.post(create,{**update,"sku":"B","name":"Other"},format="json").status_code,400)
        self.assertEqual(self.api.patch(path,{"quantity":"999"},format="json").status_code,400)
        cashier=get_user_model().objects.create_user("operator")
        Membership.objects.create(user=cashier,business=self.business,role="cashier")
        self.api.force_authenticate(cashier)
        self.assertEqual(self.api.patch(path,update,format="json").status_code,403)

    def test_workspace_dashboard_uses_journal_and_limits_financial_visibility(self):
        dashboard=self.root+"overview/"
        self.assertEqual(self.api.get(dashboard).data["financial"]["cash"],"1000.00")
        self.transaction("purchase",lines=[self.line("4","5")])
        self.transaction("sale",settlement="credit",contact=self.customer.pk,lines=[self.line("2","12")])
        self.transaction("expense",amount="1.50",memo="Courier")
        figures=self.api.get(dashboard).data["financial"]
        self.assertEqual(figures["cash"],"978.50")
        self.assertEqual(figures["customer_dues"],"24.00")
        self.assertEqual(figures["inventory_value"],"10.00")
        self.assertEqual(figures["gross_profit"],"14.00")
        self.assertEqual(figures["net_profit"],"12.50")
        cashier=get_user_model().objects.create_user("dashboard-cashier")
        self.api.force_authenticate(cashier)
        self.assertEqual(self.api.get(dashboard).status_code,404)
        Membership.objects.create(user=cashier,business=self.business,role="cashier")
        self.assertIsNone(self.api.get(dashboard).data["financial"])

    def test_profit_scenario_and_chronological_cash_forecast(self):
        self.transaction("purchase", date="2020-06-01", lines=[self.line("10","10")])
        self.transaction("sale", date="2020-06-08", lines=[self.line("2","30")])
        self.transaction("sale", date="2020-06-15", lines=[self.line("1","40")])
        self.transaction("expense", date="2020-06-22", amount="20", memo="Courier")
        self.transaction("expense", date="2020-07-01", amount="400", memo="Next period")
        path=self.root+"reports/"
        inputs={"start":"2020-06-01","end":"2020-06-28","price_change":"5","expense_change":"-10"}
        result=self.api.get(path,inputs).json()
        self.assertEqual(result["profit"],"50.00")
        self.assertEqual(result["scenario"],{"profit":"57.00","change":"7.00","sales":"105.00","expenses":"18.00"})
        self.assertEqual(result["cash_forecast"],{"start":"2020-06-29","end":"2020-07-05","weekly_net":"-5.00",
                         "closing":"1025.00","last_estimate":"0.00","last_actual":"-20.00","last_error":"20.00"})
        self.assertIsNone(self.api.get(path,{**inputs,"end":"2020-06-27"}).json()["cash_forecast"])
        self.assertEqual(self.api.get(path,{**inputs,"expense_change":-101}).status_code,400)
        self.assertEqual(Entry.objects.filter(kind="expense").count(),2)

    def test_hinglish_correction_tax_confirmation_and_retry(self):
        self.business.setup.gst_registered = True
        self.business.setup.save()
        self.product.name = "Rice"
        self.product.save()
        self.transaction("purchase",lines=[self.line("20","60")])
        before = Entry.objects.count()
        def ask(text, previous=None):
            return self.api.post(self.root+"voice-draft/", {"text":text,"previous":previous},format="json").data
        initial = ask("Aaj 10 packets rice 100 rupaye per packet beche.")
        revised = ask("quantity 8", initial["terms"])
        revised = ask("price 90 GST 5 percent intrastate", revised["terms"])
        proposal = revised["proposal"]
        preview = self.api.post(self.root+"transactions/?preview=1",proposal,format="json")
        self.assertEqual(preview.data["total"],"756.00")
        self.assertEqual(Entry.objects.count(),before)
        first = self.api.post(self.root+"transactions/",proposal,format="json")
        again = self.api.post(self.root+"transactions/",proposal,format="json")
        self.assertEqual(first.data["id"],again.data["id"])
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity,12)
        self.assertTrue(Entry.objects.get(pk=first.data["id"]).invoice_number)

    def test_weekly_history_uses_signed_tenant_postings(self):
        from datetime import timedelta
        today=timezone.localdate()
        self.transaction("purchase",date=str(today-timedelta(days=28)),lines=[self.line("5","3")])
        self.transaction("sale",date=str(today-timedelta(days=27)),lines=[self.line("2","10")])
        self.transaction("expense",date=str(today),amount="5",memo="Transport")
        weeks=self.api.get(self.root+"overview/").data["weeks"]
        self.assertEqual([w["sales"] for w in weeks],["20.00","0.00","0.00","0.00"])
        self.assertEqual([w["net_profit"] for w in weeks],["14.00","0.00","0.00","-5.00"])
        other=get_user_model().objects.create_user("limited")
        self.api.force_authenticate(other)
        self.assertEqual(self.api.get(self.root+"overview/").status_code,404)
        Membership.objects.create(user=other,business=self.business,role="cashier")
        self.assertNotIn("weeks",self.api.get(self.root+"overview/").data)

    def test_optional_cloud_actions_and_missing_keys(self):
        from unittest.mock import patch
        from django.core.files.uploadedfile import SimpleUploadedFile
        import io, wave
        from PIL import Image
        with patch.dict("os.environ",{"GEMINI_API_KEY":"","GOOGLE_VISION_API_KEY":"","RAZORPAY_KEY_ID":""}), patch("business.cloud.urlopen") as network:
            for path,data in [("transcribe/",{}),("explain/",{}),("documents/extract/",{"provider":"google"}),("payments/",{})]:
                response=self.api.post(self.root+path,data,format="json")
                self.assertEqual(response.status_code,503)
                self.assertEqual(response.data["detail"],"api key not set till now")
            network.assert_not_called()
        with patch.dict("os.environ",{"GEMINI_API_KEY":"unit-test","GOOGLE_VISION_API_KEY":"unit-test"}), patch("business.cloud.google_json") as provider:
            provider.return_value={"candidates":[{"content":{"parts":[{"text":"Example response"}]}}]}
            self.assertEqual(self.api.post(self.root+"explain/").data["answer"],"Example response")
            buf=io.BytesIO()
            with wave.open(buf,"wb") as audio:
                audio.setparams((1,2,8000,0,"NONE",""));audio.writeframes(bytes(1600))
            result=self.api.post(self.root+"transcribe/",{"audio":SimpleUploadedFile("sample.wav",buf.getvalue())})
            self.assertEqual(result.data["text"],"Example response")
            provider.return_value={"responses":[{"fullTextAnnotation":{"text":"Reviewed invoice"}}]}
            picture=io.BytesIO()
            Image.new("RGB",(10,10)).save(picture,format="PNG")
            result=self.api.post(self.root+"documents/extract/",{"provider":"google","image":SimpleUploadedFile("doc.png",picture.getvalue())})
            self.assertEqual(result.data["text"],"Reviewed invoice")

    def test_voice_financial_permissions_and_local_stock_answers(self):
        path=self.root+"voice-draft/"
        def ask(command):
            return self.api.post(path,{"text":command},format="json")
        self.assertIn("1000.00",ask("नकद शेष").data["answer"])
        self.transaction("purchase",lines=[self.line("5","4")])
        self.transaction("sale",lines=[self.line("1","11")])
        self.assertIn("11.00",ask("sales today").data["answer"])
        before=Entry.objects.count()
        self.assertEqual(ask("बेचें २ Tea दर ८").data["proposal"]["lines"][0]["quantity"],"2")
        cashier=get_user_model().objects.create_user("voice-cashier")
        Membership.objects.create(user=cashier,business=self.business,role="cashier")
        self.api.force_authenticate(cashier)
        self.assertIn("4.000",ask("stock A").data["answer"])
        self.assertEqual(ask("cash balance").status_code,403)
        self.assertEqual(Entry.objects.count(),before)

    def test_tax_inclusive_sale_and_period_report(self):
        setup=self.business.setup
        setup.gst_registered=True
        setup.save()
        self.transaction("purchase",lines=[self.line("5","4")])
        sale=self.transaction("sale",tax_treatment="intrastate",lines=[{
            **self.line("1","118.00"),"inclusive":True,"gst_rate":"18"}])
        self.assertEqual(sale.data["total"],"118.00")
        balances=self.api.get(self.root).json()["balances"]
        self.assertEqual(balances["output CGST"],"-9.00")
        self.assertEqual(balances["output SGST"],"-9.00")
        result=self.api.get(self.root+"reports/?reported_output=25.00").json()
        self.assertEqual(result["profit"],"96.00")
        self.assertEqual(result["reported_difference"],"7.00")
        self.assertEqual(result["posting_difference"],"0.00")

    def test_effective_salary_and_immutable_payslip(self):
        from .commerce_models import Employee
        staff=Employee.objects.create(business=self.business,name="Ravi",code="A1",basic_pay=1000)
        path=self.root+"operations/"
        def act(action,**fields):
            return self.api.post(path,{"action":action,"employee":staff.pk,**fields},format="json")
        self.assertEqual(act("salary",period="2020-03-01",basic_pay="1250.00").status_code,204)
        def pay(month,**extras):
            return act("pay",period=month,settlement="bank",**extras)
        self.assertEqual(pay("2020-02-01").status_code,204)
        self.assertEqual(pay("2020-03-01",overtime_hours="2").status_code,400)
        self.assertEqual(pay("2020-03-01",bonus="50",allowance="100",overtime_hours="1.25",overtime_rate="12.50",deduction="80").status_code,204)
        self.assertEqual(act("salary",period="2020-03-01",basic_pay="900").status_code,400)
        self.assertEqual(act("salary",period="2020-04-01",basic_pay="1350").status_code,204)
        staff.name="New name"
        staff.save()
        entries=list(Entry.objects.filter(kind="payroll").order_by("id"))
        self.assertEqual([e.total for e in entries],[Decimal("1000.00"),Decimal("1335.63")])
        url=self.root+f"documents/{entries[-1].pk}/"
        slip=self.api.get(url).data["payslip"]
        self.assertEqual((slip["employee"],slip["gross"],slip["deductions"]),("Ravi","1415.63","80.00"))
        self.assertEqual(slip["earnings"]["overtime_pay"],"15.63")
        old=entries[0].payslip
        old.basic_pay=None
        old.employee_name=""
        old.save()
        legacy=self.api.get(self.root+f"documents/{entries[0].pk}/").data["payslip"]
        self.assertEqual((legacy["employee"],legacy["earnings"]),("Ravi",None))
        cashier=get_user_model().objects.create_user("payslip-cashier")
        Membership.objects.create(user=cashier,business=self.business,role="cashier")
        self.api.force_authenticate(cashier)
        self.assertEqual(self.api.get(url).status_code,403)

    def test_gst_register_filters_by_period_and_preserves_supplier_snapshot(self):
        import csv
        import io
        self.business.setup.gst_registered=True
        self.business.setup.save()
        supplier=Contact.objects.create(business=self.business,kind="supplier",name="=Vendor",
                                        gstin="30AAAAA0000A1Z5",address="Old road")
        purchase=self.transaction("purchase",date="2020-05-02",contact=supplier.pk,tax_treatment="interstate",
                                  lines=[{**self.line("2","10"),"gst_rate":"18"}]).data["id"]
        supplier.gstin=""
        supplier.save()
        path=self.root+f"documents/{purchase}/"
        doc=self.api.get(path).data
        self.assertEqual(doc["seller_address"],"Old road")
        data={"request_id":str(uuid4()),"reason":"Damaged","refund_account":"cash","expected_total":"11.80","expected_credit":"0",
              "lines":[{"line":doc["lines"][0]["id"],"quantity":"1"}]}
        returned=self.api.post(path+"returns/",data,format="json")
        self.assertEqual(returned.status_code,200,returned.data)
        self.api.post(self.root+f"documents/{returned.data['id']}/reverse/",{"reason":"Correct return"},format="json")
        def register(side,start,end):
            response=self.api.get(self.root+"reports/",{"format_type":"gst-"+side,"start":start,"end":end})
            return list(csv.DictReader(io.StringIO(response.content.decode())))
        old=register("inward","2020-05-01","2020-05-31")
        self.assertEqual(len(old),1)
        self.assertEqual([old[0][k] for k in ["Counterparty","Counterparty GSTIN","Net before GST","IGST","Document total"]],
                         ["'=Vendor","30AAAAA0000A1Z5","20.00","3.60","23.60"])
        day=str(timezone.localdate())
        activity=register("inward",day,day)
        self.assertEqual([r["IGST"] for r in activity],["-1.80","1.80"])
        self.assertFalse(register("outward",day,day))

    def test_receiving_orders_and_payroll_once(self):
        def operate(action,**data):
            return self.api.post(self.root+"operations/",{"action":action,**data},format="json")
        supplier=Contact.objects.create(business=self.business,kind="supplier",name="Test supplier")
        self.assertEqual(operate("order",supplier=supplier.pk,product=self.product.pk,quantity=2,unit_price=3).status_code,204)
        order=self.api.get(self.root+"operations/").json()["orders"][0]["id"]
        for _ in range(2):
            self.assertEqual(operate("receive",order=order).status_code,204)
        self.assertEqual(self.api.get(self.root).json()["balances"]["payables"],"-6.00")
        self.assertEqual(operate("staff",code="S1",name="Example",basic_pay="100").status_code,204)
        employee=self.api.get(self.root+"operations/").json()["staff"][0]["id"]
        day=timezone.localdate()
        self.assertEqual(operate("attendance",employee=employee,date=str(day),status="present").status_code,204)
        payroll={"employee":employee,"period":str(day),"allowance":"20","deduction":"5","settlement":"bank"}
        self.assertEqual(operate("pay",**payroll).status_code,204)
        self.assertEqual(operate("pay",**payroll).status_code,400)
        self.assertEqual(self.api.get(self.root).json()["balances"]["expenses"],"120.00")

    def test_alert_recurrence_history_and_personal_state(self):
        from .tasks import refresh_business_alerts
        from .commerce_models import BusinessAlert
        path=self.root+"alerts/"
        def action(name, **data):
            return self.api.post(path,{"action":name,**data},format="json")
        def inbox():
            return self.api.get(path).json()["rows"]
        action("refresh")
        refresh_business_alerts()
        self.assertEqual(BusinessAlert.objects.filter(business=self.business).count(),1)
        first=inbox()[0]
        self.assertFalse(first["read"])
        self.assertEqual(action("snooze",id=first["id"]).status_code,204)
        self.assertFalse(inbox())
        accountant=get_user_model().objects.create_user("notifications-accountant")
        Membership.objects.create(user=accountant,business=self.business,role="accountant")
        self.api.force_authenticate(accountant)
        self.assertFalse(inbox()[0]["read"])
        self.api.force_authenticate(self.owner)
        self.assertEqual(action("restore",id=first["id"]).status_code,204)
        action("read",id=first["id"])
        self.assertTrue(inbox()[0]["read"])
        action("dismiss",id=first["id"])
        self.assertFalse(inbox())
        self.transaction("purchase",lines=[self.line("2","3")])
        refresh_business_alerts()
        self.assertIsNotNone(self.api.get(path,{"view":"history"}).json()["rows"][0]["resolved"])
        self.transaction("sale",lines=[self.line("2","5")])
        action("refresh")
        self.assertNotEqual(inbox()[0]["id"],first["id"])
        self.api.force_authenticate(get_user_model().objects.create_user("unrelated"))
        self.assertEqual(action("read",id=first["id"]).status_code,404)

    def test_local_ocr_review_does_not_post(self):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image, ImageDraw, ImageFont
        image=Image.new("RGB",(650,150),"white")
        ImageDraw.Draw(image).text((20,30),"INVOICE TOTAL 1250",font=ImageFont.load_default(size=44),fill="black")
        data=io.BytesIO()
        image.save(data,format="PNG")
        attachment=SimpleUploadedFile("sample.png",data.getvalue(),content_type="image/png")
        result=self.api.post(self.root+"documents/extract/",{"image":attachment},format="multipart")
        self.assertEqual(result.status_code,200,result.data)
        self.assertIn("1250",result.data["text"])
        reviewed=self.api.post(self.root+"documents/",{"title":"Example","category":"invoice","content":result.data["text"]},format="json")
        self.assertEqual(reviewed.status_code,201)
        self.assertEqual(len(self.api.get(self.root+"documents/").json()),1)
        self.assertFalse(Entry.objects.exists())

    def test_reversal_restores_stock_and_preserves_original(self):
        purchase=self.transaction("purchase",lines=[self.line("10","5")])
        sale=self.transaction("sale",lines=[self.line("2","9.30")])
        def reverse(entry):
            return self.api.post(self.root+f"documents/{entry.data['id']}/reverse/",{"reason":"Entry correction"},format="json")
        self.assertEqual(reverse(purchase).status_code,400)
        undo=reverse(sale)
        self.assertEqual(undo.status_code,200)
        self.assertEqual(undo.data,reverse(sale).data)
        self.assertEqual(reverse(purchase).status_code,200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity,0)
        self.assertEqual(Entry.objects.filter(kind="reversal").count(),2)
        self.assertEqual(self.api.get(self.root+"reports/").json()["profit"],"0.00")

    def test_verified_test_payment_is_isolated_and_idempotent(self):
        import hashlib
        import hmac
        import json
        from unittest.mock import patch
        from .commerce_models import SandboxPaymentLink
        self.transaction("purchase",lines=[self.line("5","4")])
        sold=self.transaction("sale",contact=self.customer.pk,settlement="credit",lines=[self.line("2","6")])
        invoice=Entry.objects.get(pk=sold.data["id"])
        link=SandboxPaymentLink.objects.create(invoice=invoice,amount_paise=1200,provider_id="plink_example")
        event={"event":"payment_link.paid","payload":{"payment_link":{"entity":{"id":link.provider_id,
               "reference_id":str(link.reference),"status":"paid","currency":"INR","amount_paid":1200}}}}
        body=json.dumps(event).encode()
        signature=hmac.new(b"test-signature-secret",body,hashlib.sha256).hexdigest()
        path="/api/integrations/razorpay/webhook/"
        with patch.dict("os.environ",{"RAZORPAY_KEY_ID":"rzp_test_fixture","RAZORPAY_KEY_SECRET":"test",
                                     "RAZORPAY_WEBHOOK_SECRET":"test-signature-secret"}):
            self.assertEqual(self.client.post(path,body,content_type="application/json").status_code,403)
            for _ in range(2):
                self.assertEqual(self.client.post(path,body,content_type="application/json",HTTP_X_RAZORPAY_SIGNATURE=signature).status_code,200)
        link.refresh_from_db()
        self.assertTrue(link.verified_paid)
        self.assertEqual(self.api.get(self.root).json()["balances"]["receivables"],"12.00")

    def test_paired_statement_import_and_bank_match(self):
        expense=self.transaction("expense",settlement="upi",amount="10.20",memo="Courier")
        self.assertEqual(expense.status_code,200)
        day=str(timezone.localdate())
        path=self.root+"bank/"
        data={"csv":f"reference,date,amount\nR1,{day},-10.20"}
        for _ in range(2):
            self.assertEqual(self.api.post(path,data,format="json").status_code,204)
        items=self.api.get(path).json()
        self.assertEqual(len(items["rows"]),1)
        match={"row":items["rows"][0]["id"],"posting":items["legs"][0]["id"]}
        self.assertEqual(self.api.post(path,match,format="json").status_code,204)
        self.assertFalse(self.api.get(path).json()["legs"])

    def test_opening_import_and_tax_boundaries(self):
        setup=self.business.setup
        setup.inventory="name,quantity\nTea,3"
        setup.customers="name,phone\nExample,123"
        setup.constitution="Sole proprietorship"
        setup.save()
        path=self.root+"opening/"
        preview=self.api.get(path).json()
        for _ in range(2):
            self.assertEqual(self.api.post(path,{**preview,"unit_costs":["1.25"]},format="json").status_code,204)
        self.assertEqual(self.api.get(self.root).json()["balances"]["inventory"],"3.75")
        tax=self.root+"tax/"
        for income,estimated in [(1200000,"0.00"),(1210000,"10400.00"),(1600000,"124800.00")]:
            result=self.api.post(tax,{"ordinary_resident":True,"period":"2025-26","income":income,"reported":0},format="json")
            self.assertEqual(result.data["estimate"],estimated)
        self.assertEqual(self.api.post(tax,{"ordinary_resident":False},format="json").status_code,400)

    def test_voice_udhaar_credit_balances_tax_reorder_and_briefing(self):
        self.business.setup.constitution = "Sole proprietorship"
        self.business.setup.gst_registered = True
        self.business.setup.save()
        rice = Product.objects.create(business=self.business, sku="RICE", name="Rice", unit="packet", reorder_level=15)
        rahul = Contact.objects.create(business=self.business, kind="customer", name="Rahul")
        self.transaction("purchase", lines=[{"product": rice.pk, "quantity": "20", "unit_price": "60"}])

        def ask(text, **extra):
            return self.api.post(self.root + "voice-draft/", {"text": text, **extra}, format="json")

        hinglish = ask("Aaj 10 packets chawal 100 rupaye mein beche")
        self.assertEqual(hinglish.status_code, 200, hinglish.data)
        self.assertEqual(hinglish.data["terms"]["product_name"], "rice")
        with_qty = ask("quantity 8", previous=hinglish.data["terms"])
        with_gst = ask("price 90 GST 5 percent", previous=with_qty.data["terms"])
        self.assertEqual(with_gst.data["proposal"]["tax_treatment"], "intrastate")
        self.assertEqual(with_gst.data["proposal"]["lines"][0]["gst_rate"], "5")
        self.assertEqual(self.api.post(self.root + "transactions/", with_gst.data["proposal"], format="json").status_code, 200)

        udhaar = ask("Rahul ke naam ₹2,000 udhaar likho")
        self.assertEqual(udhaar.status_code, 200, udhaar.data)
        self.assertEqual(udhaar.data["proposal"]["settlement"], "credit")
        self.assertEqual(udhaar.data["proposal"]["contact"], rahul.pk)
        self.assertEqual(udhaar.data["proposal"]["amount"], "2000.00")
        posted = self.api.post(self.root + "transactions/", udhaar.data["proposal"], format="json")
        self.assertEqual(posted.status_code, 200, posted.data)
        self.assertEqual(posted.data["total"], "2000.00")

        self.assertIn("2000.00", ask("Rahul ka udhaar kitna hai").data["answer"])
        gst_ans = ask("GST check").data["answer"]
        self.assertIn("Posted output GST", gst_ans)
        self.assertIn("difference INR 0.00", gst_ans)
        self.assertIn("93600.00", ask("income tax on 1400000").data["answer"])
        reorder_ans = ask("stock reorder").data["answer"]
        self.assertIn("Rice", reorder_ans)
        self.assertIn("Suggested reorder: Rice", reorder_ans)

        en_brief = ask("daily briefing", language="en-IN").data["answer"]
        hi_brief = ask("daily briefing", language="hi-IN").data["answer"]
        self.assertIn("Today's sales are INR 2720.00", en_brief)
        self.assertIn("आज की शुद्ध बिक्री INR 2720.00 है", hi_brief)

        # Single-'a' "Udhar" for a customer not yet in Contacts: preview does not persist, confirm creates atomically.
        new_udhar = ask("Vikram ke naam 2000 Udhar Likho")
        self.assertEqual(new_udhar.status_code, 200, new_udhar.data)
        self.assertEqual(new_udhar.data["proposal"]["new_customer"], "Vikram")
        self.assertEqual(new_udhar.data["proposal"]["amount"], "2000.00")
        self.assertEqual(self.api.post(self.root + "transactions/?preview=1", new_udhar.data["proposal"], format="json").status_code, 200)
        self.assertFalse(Contact.objects.filter(business=self.business, name="Vikram").exists())
        self.assertEqual(self.api.post(self.root + "transactions/", new_udhar.data["proposal"], format="json").status_code, 200)
        self.assertTrue(Contact.objects.filter(business=self.business, name="Vikram").exists())
        self.assertIn("2000.00", ask("Vikram ka udhar kitna hai").data["answer"])

        from unittest.mock import patch
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            missing = ask("bhai vikram ka hisab batao", provider="gemini")
            self.assertEqual(missing.status_code, 503)
            self.assertEqual(missing.data["detail"], "api key not set till now")
        with patch.dict("os.environ", {"GEMINI_API_KEY": "unit-test"}), patch("business.cloud.google_json") as provider:
            provider.return_value = {"candidates": [{"content": {"parts": [{"text": "{\"intent\":\"customer_balance\",\"customer_name\":\"Vikram\"}"}]}}]}
            ai = ask("bhai vikram ka hisab batao", provider="gemini")
            self.assertEqual(ai.status_code, 200)
            self.assertIn("2000.00", ai.data["answer"])

        cashier = get_user_model().objects.create_user("voice-books-cashier")
        Membership.objects.create(user=cashier, business=self.business, role="cashier")
        self.api.force_authenticate(cashier)
        self.assertIn("2000.00", ask("Rahul ka udhaar kitna hai").data["answer"])
        self.assertIn("Rice", ask("stock reorder").data["answer"])
        self.assertEqual(ask("GST check").status_code, 403)
        self.assertEqual(ask("income tax on 1400000").status_code, 403)
        self.assertEqual(ask("daily briefing").status_code, 403)

    def test_invoice_ocr_to_purchase_and_missing_ai_keys(self):
        import io
        from unittest.mock import patch
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image, ImageDraw, ImageFont

        self.business.setup.gst_registered = True
        self.business.setup.save()
        supplier = Contact.objects.create(business=self.business, kind="supplier", name="Peepal Wholesale")
        rice = Product.objects.create(business=self.business, sku="RICE", name="Rice", unit="packet")
        image = Image.new("RGB", (900, 260), "white")
        ImageDraw.Draw(image).text(
            (20, 20),
            "Supplier: Peepal Wholesale\nRICE Qty: 5 Rate: 60\nIGST 12%",
            font=ImageFont.load_default(size=36),
            fill="black",
        )
        data = io.BytesIO()
        image.save(data, format="PNG")
        attachment = SimpleUploadedFile("invoice.png", data.getvalue(), content_type="image/png")
        result = self.api.post(self.root + "documents/extract/", {"image": attachment}, format="multipart")
        self.assertEqual(result.status_code, 200, result.data)
        extracted = result.data["extracted"]
        self.assertEqual(extracted["supplier_id"], str(supplier.pk))
        self.assertEqual(extracted["product_id"], str(rice.pk))
        self.assertEqual(extracted["quantity"], "5")
        self.assertEqual(extracted["unit_price"], "60")
        self.assertEqual(extracted["tax_treatment"], "interstate")
        self.assertEqual(extracted["gst_rate"], "12")

        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            missing_parse = self.api.post(self.root + "documents/parse/", {"text": result.data["text"], "provider": "gemini"}, format="json")
            self.assertEqual(missing_parse.status_code, 503)
            self.assertEqual(missing_parse.data["detail"], "api key not set till now")
            missing_growth = self.api.post(self.root + "explain/", {"mode": "growth"}, format="json")
            self.assertEqual(missing_growth.status_code, 503)
            self.assertEqual(missing_growth.data["detail"], "api key not set till now")

        with patch.dict("os.environ", {"GEMINI_API_KEY": "unit-test"}), patch("business.cloud.google_json") as provider:
            provider.return_value = {"candidates": [{"content": {"parts": [{"text": "Focus on fast-moving stock."}]}}]}
            self.assertEqual(self.api.post(self.root + "explain/", {"mode": "growth"}, format="json").data["answer"], "Focus on fast-moving stock.")

        purchase_payload = {
            "kind": "purchase",
            "settlement": "credit",
            "contact": int(extracted["supplier_id"]),
            "request_id": str(uuid4()),
            "tax_treatment": extracted["tax_treatment"],
            "memo": extracted["memo"],
            "lines": [{
                "product": int(extracted["product_id"]),
                "quantity": extracted["quantity"],
                "unit_price": extracted["unit_price"],
                "gst_rate": extracted["gst_rate"],
            }],
        }
        posted = self.api.post(self.root + "transactions/", purchase_payload, format="json")
        self.assertEqual(posted.status_code, 200, posted.data)
        self.assertEqual(posted.data["total"], "336.00")
        rice.refresh_from_db()
        self.assertEqual(rice.quantity, 5)
        self.assertEqual(self.api.get(self.root).json()["balances"]["payables"], "-336.00")

    def test_voice_full_dashboard_control(self):
        from unittest.mock import patch

        path = self.root + "voice-draft/"
        def ask(command, **extra):
            return self.api.post(path, {"text": command, **extra}, format="json")

        # 1. Navigation
        nav = ask("show reports")
        self.assertEqual(nav.status_code, 200, nav.data)
        self.assertEqual(nav.data.get("navigate"), "Reports")

        # 2. Add product
        prod = ask("add product Sugar SKU SUGAR unit kg")
        self.assertEqual(prod.status_code, 200, prod.data)
        self.assertEqual(prod.data.get("created"), "product")
        self.assertTrue(Product.objects.filter(business=self.business, sku="SUGAR").exists())

        # 3. Add contact
        cust = ask("add customer Mohan")
        self.assertEqual(cust.status_code, 200, cust.data)
        self.assertEqual(cust.data.get("created"), "contact")
        self.assertTrue(Contact.objects.filter(business=self.business, name="Mohan").exists())

        # 4. Expense proposal
        exp = ask("expense 500 for electricity")
        self.assertEqual(exp.status_code, 200, exp.data)
        self.assertEqual(exp.data["proposal"]["kind"], "expense")
        self.assertEqual(exp.data["proposal"]["amount"], "500.00")

        # 5. Purchase proposal (requires supplier in contacts)
        supplier = Contact.objects.create(business=self.business, kind="supplier", name="Peepal")
        purch = ask("purchase 10 Tea from Peepal at 60")
        self.assertEqual(purch.status_code, 200, purch.data)
        self.assertEqual(purch.data["proposal"]["kind"], "purchase")
        self.assertEqual(purch.data["proposal"]["contact"], supplier.pk)

        # 6. Receipt proposal & Outstanding query (seed credit sale first)
        canteen = Contact.objects.create(business=self.business, kind="customer", name="Canteen")
        self.transaction("purchase", lines=[self.line("5", "10")])
        self.transaction("sale", settlement="credit", contact=canteen.pk, lines=[self.line("2", "150")])
        rec = ask("receipt 200 from Canteen")
        self.assertEqual(rec.status_code, 200, rec.data)
        self.assertEqual(rec.data["proposal"]["kind"], "receipt")
        self.assertEqual(rec.data["proposal"]["amount"], "200.00")

        dues = ask("who owes me")
        self.assertEqual(dues.status_code, 200, dues.data)
        self.assertIn("300.00", dues.data["answer"])
        self.assertIn("Canteen", dues.data["answer"])

        # 7. Profit query
        prof = ask("profit")
        self.assertEqual(prof.status_code, 200, prof.data)
        self.assertIn("net profit", prof.data["answer"])

        # 8. Government schemes & Business advice
        schemes = ask("government schemes")
        self.assertEqual(schemes.status_code, 200, schemes.data)
        self.assertIn("MUDRA", schemes.data["answer"])

        advice = ask("business advice")
        self.assertEqual(advice.status_code, 200, advice.data)
        self.assertTrue(len(advice.data["answer"]) > 20)

        # 9. Gemini intent routing for new intents
        with patch.dict("os.environ", {"GEMINI_API_KEY": "unit-test"}), patch("business.cloud.google_json") as provider:
            provider.return_value = {"candidates": [{"content": {"parts": [{"text": "{\"intent\":\"navigate\",\"tab\":\"Stock\"}"}]}}]}
            ai_nav = ask("inventory dikhao", provider="gemini")
            self.assertEqual(ai_nav.status_code, 200, ai_nav.data)
            self.assertEqual(ai_nav.data.get("navigate"), "Stock")

    def test_pdf_invoice_health_score_anomalies_and_predictive(self):
        self.transaction("purchase", lines=[self.line("10", "10")])
        s1 = self.transaction("sale", lines=[self.line("2", "50")])
        s2 = self.transaction("sale", lines=[self.line("2", "50")])
        self.assertEqual(s1.status_code, 200)
        self.assertEqual(s2.status_code, 200)

        # 1. PDF invoice download
        pdf_res = self.api.get(self.root + f"documents/{s1.data['id']}/?format_type=pdf")
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        self.assertTrue(pdf_res.content.startswith(b"%PDF-1.4"))

        # 2. Health score in overview
        ov = self.api.get(self.root + "overview/").json()
        self.assertIn("health_score", ov)
        self.assertGreaterEqual(ov["health_score"]["score"], 0)
        self.assertLessEqual(ov["health_score"]["score"], 100)

        # 3. Anomaly detection & predictive analytics in reports
        rep = self.api.get(self.root + "reports/").json()
        self.assertTrue(any(a["type"] == "duplicate" for a in rep["anomalies"]))
        self.assertIn("next_month_revenue", rep["predictive"])
        self.assertTrue(len(rep["predictive"]["top_demand"]) >= 1)

    def test_voice_delete_product_add_employee_and_incomplete_intents(self):
        from .commerce_models import Employee

        path = self.root + "voice-draft/"
        def ask(command, **extra):
            return self.api.post(path, {"text": command, **extra}, format="json")

        # Multi-turn slot-filling: add product (all details at once)
        p1 = ask("I want to list another item in my business")
        self.assertEqual(p1.status_code, 200)
        self.assertEqual(p1.data["pending_action"]["type"], "add_product")
        p2 = ask("Basmati Rice", pending_action=p1.data["pending_action"])
        self.assertEqual(p2.data["pending_action"]["step"], "details")
        p3 = ask("SKU BASMATI unit kg reorder 10", pending_action=p2.data["pending_action"])
        self.assertEqual(p3.data.get("created"), "product")
        self.assertTrue(Product.objects.filter(business=self.business, sku="BASMATI").exists())

        # Multi-turn slot-filling: step-by-step (unit -> sku -> reorder), must wait until end
        s1 = ask("I want to add a new item")
        s2 = ask("atta", pending_action=s1.data["pending_action"])
        self.assertEqual(s2.data["pending_action"]["step"], "details")
        self.assertIsNone(s2.data.get("navigate"))
        s3 = ask("kg", pending_action=s2.data["pending_action"])
        self.assertEqual(s3.data["pending_action"]["step"], "sku")
        self.assertIsNone(s3.data.get("created"))
        self.assertIsNone(s3.data.get("navigate"))
        self.assertFalse(Product.objects.filter(business=self.business, name="Atta").exists())
        s4 = ask("ATTA10", pending_action=s3.data["pending_action"])
        self.assertEqual(s4.data["pending_action"]["step"], "reorder")
        self.assertIsNone(s4.data.get("created"))
        self.assertIsNone(s4.data.get("navigate"))
        s5 = ask("5", pending_action=s4.data["pending_action"])
        self.assertEqual(s5.data.get("created"), "product")
        self.assertEqual(s5.data.get("navigate"), "Stock")
        atta = Product.objects.get(business=self.business, sku="ATTA10")
        self.assertEqual(atta.unit, "kg")
        self.assertEqual(atta.reorder_level, 5)

        # Delete product
        del_res = ask("delete product Basmati Rice")
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(Product.objects.filter(business=self.business, sku="BASMATI").exists())

        # Multi-turn slot-filling: add employee
        e1 = ask("I want to add another employee in my business")
        self.assertEqual(e1.status_code, 200)
        self.assertEqual(e1.data["pending_action"]["type"], "add_employee")
        e2 = ask("Ravi", pending_action=e1.data["pending_action"])
        self.assertEqual(e2.data["pending_action"]["step"], "details")
        e3 = ask("15000", pending_action=e2.data["pending_action"])
        self.assertEqual(e3.data.get("created"), "employee")
        self.assertTrue(Employee.objects.filter(business=self.business, name="Ravi").exists())

        # Query employees -> lists employee and navigates to Operations
        q_emp = ask("where can I see my employees")
        self.assertEqual(q_emp.status_code, 200)
        self.assertEqual(q_emp.data.get("navigate"), "Operations")
        self.assertIn("Ravi", q_emp.data["answer"])

    def test_tier2_crm_suppliers_dead_stock_expiry_hsn_leave_and_agents(self):
        from datetime import timedelta
        from django.utils import timezone
        from .commerce_models import Employee, PurchaseOrder, StockBatch

        # Seed dead stock & expiring batch
        dead_prod = Product.objects.create(
            business=self.business, sku="DEAD1", name="Old Soap", unit="piece", quantity=Decimal("10"), stock_value=Decimal("250.00")
        )
        today = timezone.localdate()
        StockBatch.objects.create(product=dead_prod, code="B-EXP", expiry=today + timedelta(days=5), quantity=Decimal("10"))

        # Seed customer sale for CRM insights & supplier PO for supplier performance
        cust = Contact.objects.create(business=self.business, kind="customer", name="Meera Traders", phone="9876543210")
        sup = Contact.objects.create(business=self.business, kind="supplier", name="Wholesale Hub")
        PurchaseOrder.objects.create(business=self.business, supplier=sup, product=dead_prod, quantity=Decimal("10"), unit_price=Decimal("25.00"))
        active_prod = Product.objects.create(
            business=self.business, sku="ACT1", name="Active Rice", unit="kg", quantity=Decimal("10"), stock_value=Decimal("500.00")
        )
        sale_res = self.transaction("sale", settlement="cash", date=str(today), contact=cust.pk, lines=[{"product": active_prod.pk, "quantity": "2", "unit_price": "100.00"}])
        self.assertEqual(sale_res.status_code, 200)

        # Reports: CRM insights, supplier performance, dead stock
        rep = self.api.get(self.root + "reports/").json()
        self.assertTrue(any(c["name"] == "Meera Traders" for c in rep["crm_insights"]))
        self.assertTrue(any(s["name"] == "Wholesale Hub" for s in rep["supplier_performance"]))
        self.assertTrue(any(d["sku"] == "DEAD1" for d in rep["dead_stock"]))

        # Overview: expiring batches
        ov = self.api.get(self.root + "overview/").json()
        self.assertTrue(any(b["code"] == "B-EXP" for b in ov["expiring_batches"]))

        # Voice: HSN/SAC lookup + Payroll leave + named agent tag
        hsn = self.api.post(self.root + "voice-draft/", {"text": "HSN code for rice"}, format="json").json()
        self.assertEqual(hsn["agent"], "GST & Tax Agent")
        self.assertIn("1006", hsn["answer"])

        sac = self.api.post(self.root + "voice-draft/", {"text": "SAC for transport"}, format="json").json()
        self.assertIn("9965", sac["answer"])

        Employee.objects.create(business=self.business, name="Ravi", code="E10", basic_pay=Decimal("15000"))
        leave_res = self.api.post(self.root + "voice-draft/", {"text": "mark Ravi leave today"}, format="json").json()
        self.assertEqual(leave_res["agent"], "Payroll Agent")
        self.assertEqual(leave_res["created"], "attendance")

        ops = self.api.get(self.root + "operations/").json()
        self.assertTrue(any(l["employee__name"] == "Ravi" and l["leave"] == 1 for l in ops["leave_summary"]))

    def test_tier3_emi_udyam_and_reminder_endpoint(self):
        emi = self.api.post(self.root + "voice-draft/", {"text": "EMI 100000 at 12% for 12 months"}, format="json").json()
        self.assertEqual(emi["agent"], "Finance Agent")
        self.assertIn("8,884.88", emi["answer"])

        udyam = self.api.post(self.root + "voice-draft/", {"text": "udyam registration"}, format="json").json()
        self.assertEqual(udyam["agent"], "Growth & Compliance Agent")
        self.assertIn("udyamregistration.gov.in", udyam["answer"])

        cust = Contact.objects.create(business=self.business, kind="customer", name="Sita Stores")
        sale = self.transaction("sale", settlement="credit", contact=cust.pk, amount="500.00")
        self.assertEqual(sale.status_code, 200)
        inv_id = sale.json()["id"]

        bad = self.api.post(self.root + "reminders/send/", {"invoice": inv_id, "channel": "pigeon"}, format="json")
        self.assertEqual(bad.status_code, 400)

        unconfigured = self.api.post(self.root + "reminders/send/", {"invoice": inv_id, "channel": "whatsapp"}, format="json")
        self.assertEqual(unconfigured.status_code, 503)
        self.assertEqual(unconfigured.json()["detail"], "api key not set till now")
