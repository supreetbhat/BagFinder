# Intent: BagFinder

## 1. The problem
A person loses their bag on a train while getting off. By the time they notice that the bag is missing, the train has already left the station. Someone hands the bag to the lost and found at some other railway station, but the person who is missing it has no idea where it is. In today's process they have to call or ask at the lost and found office near their house. That office has no idea where the bag is and can only take the complaint. Even if I assume there is a centralised lost and found office, there are hundreds or thousands of bags to go through, which is difficult and time-consuming, with a low probability of finding the bag.

## 2. Who uses it
The clerk in charge of a lost and found station uses it. They upload photos of the bag from multiple angles and submit them with the current location (which station).
The clerk's side should be accessible only to station clerks, so that the information is validated and correct. Normal users won't have access to it, because they might give wrong information.
A normal user (who lost their bag) opens the portal, gives photos or text or both explaining their bag, and finds the matches.

## 3. What success looks like
Since it is a small project, in version 1 I expect that if a user opens the portal and explains their bag or uploads a photo of it, they get the bag's photo and location. If there are similar bags, it should show all of them with their locations.
The right bag is in the top 5 for at least 80% of searches, among 500+ bags, in under 2 seconds.

## 4. What a wrong answer costs
In this portal we say "this bag might be your bag" and that it is located at this address. But without verifying and confirming that it is their bag, a clerk won't allow them to take it.
For example, if there is a laptop in the bag, they have to unlock it, or they have to tell the clerk the contents of the bag. If the system shows the wrong bag, the only disadvantage is that they travelled for it thinking it was theirs. The system never reveals any data about the contents, and it never gets that data.

There might be many reasons for a wrong match:
1. The bag has not been scanned or handed over to the lost and found yet.
2. There are many similar bags. They might need to visit more than one station, which is still better than having no idea where the bag is.

## 5. Not in version 1
1. No login for the user side (the person who lost their bag).
2. No company single sign-on for clerks. At first I planned no check of the clerk's ID at all. I changed that: clerks now log in with their organisation email (decision 2 in `decisions.md`).
3. No fancy UI.
