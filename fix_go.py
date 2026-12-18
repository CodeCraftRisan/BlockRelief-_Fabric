import re

with open('/root/chaincode-blockrelief/blockrelief_v2.go', 'r') as f:
    content = f.read()

# Fix missing braces in slice declarations
content = content.replace('donations := []Donation', 'donations := []Donation{}')

with open('/root/chaincode-blockrelief/blockrelief_v2.go', 'w') as f:
    f.write(content)

print('Fixed missing braces in blockrelief_v2.go')
