with open('/root/chaincode-blockrelief/blockrelief_v2.go', 'r') as f:
    content = f.read()

# Fix double braces
content = content.replace('donations := []Donation{}{}', 'donations := []Donation{}')

with open('/root/chaincode-blockrelief/blockrelief_v2.go', 'w') as f:
    f.write(content)

print('Fixed double braces')
