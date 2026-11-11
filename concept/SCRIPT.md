# Optic concept trailer: narration

**logo** (0s to 6s)  
This is Optic. A trust check for every document before it reaches your A.I.

**problem** (6s to 22s)  
Teams feed PDFs and scans into language models and vector databases every day. But a machine does not read a page the way a person does. Small, human-readable changes can make OCR drop a part number or a quantity, and nobody notices.

**scan** (22s to 48s)  
Drop a document in. Optic renders the page, runs two readers, extracts confidence and disagreement features, and scores it. Here is a maintenance order with one faded line. To a person, the page looks fine. The machine read the part number as a dash, and the quantity as punctuation. Optic flags the file for review and shows exactly which fields it could not trust.

**integrate** (48s to 64s)  
Optic fits where documents already flow. Drop files into an S3 bucket, and every object comes back tagged. Add one line to your ingestion code. Or turn on the browser extension, and uploads to any chat assistant are checked first.

**arch** (64s to 86s)  
Under the hood, requests enter through API Gateway. A Lambda container runs Tesseract and the detector. Verdicts land in DynamoDB, files in S3. The model is a gradient boosted classifier, trained on the red team sweep: two thousand four hundred attacked pages with known ground truth. Everything deploys from one C.D.K. stack.

**close** (86s to 92s)  
Optic. Know what your A.I. is actually reading.
