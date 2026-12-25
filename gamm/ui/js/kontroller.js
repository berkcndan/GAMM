// Jest -> eylem. Yeni komut için bir satır ekle:
//   { jest: 'zafer', ad: 'Ne görünür', sure: 1, eylem: { soyle: 'GAMM’a yazacağın cümle' } }     ya da   eylem: { yap: 'sustur' }
// jest: basparmak | zafer | yumruk | acik | isaret        sure: kaç saniye basılı tutulacağı
// "soyle" sohbete yazılmış gibi çalışır; onay isteyen işler yine ekrandan (elle değil) onaylanır.
export const KONTROLLER = [
  { jest: 'basparmak', ad: 'Aydınlat beni', sure: 1, eylem: { soyle: 'aydınlat beni' } },
  { jest: 'zafer', ad: 'Dinle', sure: .9, eylem: { yap: 'mikrofon' } },
  { jest: 'yumruk', ad: 'Sustur', sure: 1.6, eylem: { yap: 'sustur' } },
];
